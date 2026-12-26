package actr

import (
	"math"
	"slices"
)

// Loops keeps a session's last eight instructions in a bounded ring: how far
// each one's tool loop grew the prompt, and how many requests it took.
type Loops struct {
	Growth, Length [8]int32
	N              int
	start, peak    int32
	cur            int32
	Total          int32
	added          int32 // tokens the current request added
	last           int32
}

// Begin files the loop before o, if o starts a new one. Policies call it before
// they decide, so that the loop just finished informs the decision.
func (l *Loops) Begin(o *Obs) {
	if !o.Aux {
		l.added = max(int32(o.Est)-l.last, 0)
	}
	if o.Tool || o.Aux || l.cur == 0 {
		return
	}
	l.Growth[l.N%8], l.Length[l.N%8], l.cur = l.peak-l.start, l.cur, 0
	l.N++
}

// See records a completed request.
func (l *Loops) See(o *Obs) {
	if o.Aux {
		return
	}
	l.Begin(o)
	if !o.Tool {
		l.start, l.peak, l.cur = int32(o.Est), int32(o.Est), 0
	}
	l.peak = max(l.peak, int32(o.Est))
	l.last = int32(o.Est)
	l.cur++
	l.Total++
}

func (l *Loops) Held() int { return min(l.N, 8) }

// Requests is upstream's estimate of the requests in the coming loop.
func (l *Loops) Requests() float64 {
	sum, n := float64(LoopPrior*LoopWeight), float64(LoopWeight)
	for _, v := range l.Length[:l.Held()] {
		sum += float64(v)
		n++
	}
	return sum / n
}

// Headroom is the q-quantile of loop growth over the session's loops and the
// prior's points.
func (l *Loops) Headroom(prior []int, q float64) int {
	var buf [32]int
	pool := append(buf[:0], prior[:min(len(prior), 16)]...)
	for _, v := range l.Growth[:l.Held()] {
		pool = append(pool, int(v))
	}
	if len(pool) == 0 {
		return 0
	}
	slices.Sort(pool)
	return pool[max(min(int(math.Ceil(q*float64(len(pool))))-1, len(pool)-1), 0)]
}

// Risk is a fitted forecast of whether the tool loop starting now outgrows a
// given room. It comes from training data and is never updated by a session.
type Risk struct {
	Growth []int     `json:"growth"`         // 16 quantile points of loop growth
	Tail   []float64 `json:"tail"`           // share of loops growing past 512·2^(i/2)
	Coef   []float64 `json:"coef,omitempty"` // logistic coefficients over Features
	Tau    float64   `json:"tau,omitempty"`  // spread of the log-odds between repositories
	Bins   []Bin     `json:"bins,omitempty"` // loops by how far they grow, narrowest first
	Client Client    `json:"client"`         // what a compaction is expected to leave
}

// Bin is the loops that grow by at most Upto tokens and more than the bin
// before: their mean growth and requests.
type Bin struct {
	Upto     int     `json:"upto"`
	Growth   float64 `json:"growth"`
	Requests float64 `json:"requests"`
}

// Client describes what an agent does when the router's model cannot hold its
// request: it sends the history to be summarized and goes on from the summary.
type Client struct {
	Static     int `json:"static"`      // system prompt and tools a compaction keeps
	Summary    int `json:"summary"`     // what replaces the history
	SummaryOut int `json:"summary_out"` // tokens written to make it
}

const MaxBins = 14

// Future is one way the coming loop may go, with its chance.
type Future struct{ P, Growth, Requests float64 }

// Futures spreads the logistic forecast over the bins. shift moves its
// log-odds, for the ends of an interval.
func (r *Risk) Futures(l *Loops, est int, shift float64, out *[MaxBins]Future) []Future {
	left := 1.0
	n := min(len(r.Bins), MaxBins)
	for i, b := range r.Bins[:n] {
		past := 0.0
		if i < n-1 {
			past = r.Rich(l, est, b.Upto)
			if shift != 0 {
				past = 1 / (1 + math.Exp(-logit(past)-shift))
			}
			past = min(past, left)
		}
		out[i] = Future{left - past, b.Growth, b.Requests}
		left = past
	}
	return out[:n]
}

// Curve interpolates Tail at room tokens.
func (r *Risk) Curve(room int) float64 {
	if r == nil || len(r.Tail) == 0 {
		return 0
	}
	if room < 512 {
		x := float64(max(room, 0)) / 512
		return 1 - x*(1-r.Tail[0])
	}
	x := 2 * math.Log2(float64(room)/512)
	i := int(x)
	if i >= len(r.Tail)-1 {
		return r.Tail[len(r.Tail)-1]
	}
	return r.Tail[i] + (x-float64(i))*(r.Tail[i+1]-r.Tail[i])
}

// Session shrinks the session's own share of loops past room towards the
// curve, which counts as weight loops.
func (r *Risk) Session(l *Loops, weight float64, room int) float64 {
	over, n := weight*r.Curve(room), weight+float64(l.Held())
	for _, v := range l.Growth[:l.Held()] {
		if int(v) > room {
			over++
		}
	}
	if n == 0 {
		return 0
	}
	return over / n
}

const NumFeatures = 8

func logit(p float64) float64 {
	p = min(max(p, 1e-5), 1-1e-5)
	return math.Log(p / (1 - p))
}

func lg(x int32) float64 { return math.Log2(1 + float64(max(x, 0))/1024) }

// Features describes a loop start and a room for the logistic forecast.
func (r *Risk) Features(l *Loops, est, room int) [NumFeatures]float64 {
	mean, n := 0.0, float64(l.Held())
	for _, v := range l.Growth[:l.Held()] {
		mean += lg(v)
	}
	last := 0.0
	if l.N > 0 {
		last = lg(l.Growth[(l.N-1)%8])
	}
	return [NumFeatures]float64{1, logit(r.Curve(room)), logit(r.Session(l, 8, room)), mean / (n + 2), last, n / 8, math.Log2(1+float64(est)/1024) - 6, lg(l.added)}
}

// Rich is the logistic forecast, or the curve where it was not fitted.
func (r *Risk) Rich(l *Loops, est, room int) float64 {
	if r == nil || len(r.Coef) != NumFeatures {
		return r.Curve(room)
	}
	x, z := r.Features(l, est, room), 0.0
	for i, c := range r.Coef {
		z += c * x[i]
	}
	return 1 / (1 + math.Exp(-z))
}

// Interval widens p by z spreads of the log-odds, narrowed as the session
// shows more loops.
func (r *Risk) Interval(l *Loops, p, z float64) (lo, hi float64) {
	d := z * r.Tau / math.Sqrt(1+float64(l.Held())/4)
	c := logit(p)
	return 1 / (1 + math.Exp(d-c)), 1 / (1 + math.Exp(-d-c))
}
