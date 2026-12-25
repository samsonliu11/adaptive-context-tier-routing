package main

import (
	"compress/gzip"
	"encoding/csv"
	"hash/fnv"
	"io"
	"math"
	"math/rand/v2"
	"os"
	"strconv"
)

// Request is one model call of a session, exogenous to the routing policy.
type Request struct {
	T, Dur      float64
	In, Out     int
	Reserve     int     // client output limit
	Est         float64 // router token estimate over the true count
	Parent, LCP int     // latest earlier request sharing the longest prefix, and that prefix
	Tool        bool    // continues a tool loop of Parent
	Bound       bool    // provider state ties the request to Parent's model
	Evict       bool    // the router lost this session's memory before the request
	Down        uint32  // bitmask of candidates whose provider is failing
}

// Session is one agent session.
type Session struct {
	ID       string
	Deny     uint32 // candidates policy or capability excludes
	Unpriced uint32 // candidates with no configured price
	Lag      int    // usage receipts arrive this many requests late
	Reqs     []Request
}

type gen struct {
	r       *rand.Rand
	s       Session
	t       float64
	ctx     int // tokens the next request resends
	last    int // index of the last request of the main chain
	static  int
	reserve int
	cut     bool // the next request keeps only the static prefix
	reset   bool // the next request starts a new session
}

func (g *gen) logn(median, sigma float64) float64 {
	return median * math.Exp(sigma*g.r.NormFloat64())
}

func (g *gen) between(a, b int) int { return a + g.r.IntN(b-a+1) }

// call appends a request that resends the conversation plus add new tokens.
func (g *gen) call(add int, tool bool) {
	in := g.ctx + add
	out := int(min(max(g.logn(500, 1.1), 20), 20_000))
	out = min(out, g.reserve)
	gap := g.logn(3, .8)
	if !tool {
		gap = g.logn(60, 1.4)
	}
	g.t += gap
	q := Request{T: g.t, Dur: 1 + float64(out)/60, In: in, Out: out, Reserve: g.reserve, Est: 1, Parent: g.last, LCP: min(g.ctx, in), Tool: tool && g.last >= 0}
	if g.last < 0 {
		q.LCP = 0
	} else {
		q.LCP = min(q.LCP, g.s.Reqs[g.last].In)
		if g.cut {
			q.LCP = min(q.LCP, g.static)
		}
	}
	g.cut = false
	q.Evict, g.reset = g.reset, false
	g.t += q.Dur
	g.s.Reqs = append(g.s.Reqs, q)
	g.last = len(g.s.Reqs) - 1
	g.ctx = in + out
}

// loop is one instruction: a user turn and its tool turns.
func (g *gen) loop(n int, median, sigma float64) {
	for i := 0; i < n; i++ {
		g.call(int(min(max(g.logn(median, sigma), 10), 120_000)), i > 0)
	}
}

func (g *gen) turns(mean float64) int { return 1 + int(g.r.ExpFloat64()*(mean-1)) }

// shrink rewrites the history to size tokens: the next request shares only
// the static prefix with the last one.
func (g *gen) shrink(size int) {
	g.ctx = max(size, g.static+500)
	g.cut = true
}

// side is a short unrelated call inside the session, such as a title.
func (g *gen) side(in int) {
	g.t += g.logn(4, .5)
	out := g.between(20, 300)
	g.s.Reqs = append(g.s.Reqs, Request{T: g.t, Dur: 1, In: in, Out: out, Reserve: min(g.reserve, 4096), Est: 1, Parent: -1})
	g.t++
}

// scenarios are the workload families of the study, in the brief's order.
var scenarios = []string{
	"01-monotone", "02-decreasing", "03-alternating", "04-sudden-large", "05-coding-agent",
	"06-long-tool-loops", "07-compaction", "08-resets", "09-concurrent-users", "10-failures",
	"11-missing-price", "12-cache-invalidation", "13-bad-estimates", "14-output-budgets", "15-expensive-wide",
	"16-wide-cheaper", "17-adversarial", "18-out-of-order", "19-memory-loss", "20-non-portable",
}

// scenarioPool is the candidate pool a scenario runs on.
func scenarioPool(name string) string {
	switch name {
	case "15-expensive-wide":
		return "S-steep"
	case "16-wide-cheaper":
		return "S-widecheap"
	}
	return "S-mono"
}

// agent is the shared coding-agent process: loops, growth, and a client that
// compacts once its context passes limit.
func (g *gen) agent(instr int, meanLoop, median float64, limit int, hook func(i int)) {
	for i := 0; i < instr; i++ {
		if hook != nil {
			hook(i)
		}
		for j, n := 0, g.turns(meanLoop); j < n; j++ {
			if g.ctx > limit {
				g.shrink(g.static + g.between(6_000, 20_000))
			}
			g.call(int(min(max(g.logn(median, 1.2), 10), 120_000)), j > 0)
		}
	}
}

func generate(name string, seed uint64, k int) Session {
	h := fnv.New64a()
	h.Write([]byte(name))
	g := &gen{r: rand.New(rand.NewPCG(seed, h.Sum64()+uint64(k)*0x9e3779b97f4a7c15)), last: -1, reserve: 8192}
	g.s.ID = name + "/" + strconv.FormatUint(seed, 10) + "/" + strconv.Itoa(k)
	g.static = g.between(8_000, 22_000)
	g.ctx = g.static
	limit := g.between(150_000, 420_000)
	coding := func(hook func(int)) { g.agent(g.between(10, 24), 8, 1500, limit, hook) }
	switch name {
	case "01-monotone":
		g.agent(g.between(14, 28), 8, 2200, 900_000, nil)
	case "02-decreasing":
		g.static = 1_000
		for _, size := range []int{180_000, 90_000, 20_000, 2_000} {
			g.shrink(int(float64(size) * (0.85 + 0.3*g.r.Float64())))
			for i, n := 0, g.between(1, 5); i < n; i++ {
				g.loop(g.turns(5), 700, 1)
			}
		}
	case "03-alternating":
		g.ctx = g.between(130_000, 220_000)
		g.agent(g.between(10, 20), 4, 900, 900_000, func(int) {
			for i, n := 0, g.between(1, 3); i < n; i++ {
				g.side(g.between(300, 4_000))
			}
		})
	case "04-sudden-large":
		g.agent(g.between(10, 20), 6, 900, 900_000, func(i int) {
			if i > 0 && g.r.Float64() < .2 {
				keep := g.ctx
				g.ctx += g.between(120_000, 350_000)
				g.loop(g.turns(3), 500, 1)
				if g.r.Float64() < .5 {
					g.shrink(keep)
				}
			}
		})
	case "06-long-tool-loops":
		g.agent(g.between(3, 7), 45, 1800, 900_000, nil)
	case "07-compaction":
		g.agent(g.between(16, 32), 8, 3000, g.between(140_000, 260_000), nil)
	case "08-resets":
		coding(func(i int) {
			if i > 0 && g.r.Float64() < .25 {
				g.last, g.ctx, g.reset = -1, g.static, true
			}
		})
	case "12-cache-invalidation":
		coding(func(int) {
			if g.r.Float64() < .5 {
				g.t += g.logn(1200, 1)
			}
			if g.r.Float64() < .15 {
				g.cut = true
			}
		})
	case "14-output-budgets":
		budgets := []int{1024, 8192, 32_000, 64_000, 128_000}
		g.reserve = budgets[g.r.IntN(len(budgets))]
		coding(func(int) {
			if g.r.Float64() < .2 {
				g.reserve = budgets[g.r.IntN(len(budgets))]
			}
		})
	case "17-adversarial":
		// Low phases last about as long as a demotion needs to pay back.
		for i, n := 0, g.between(5, 10); i < n; i++ {
			g.shrink(g.between(140_000, 220_000))
			g.loop(g.between(1, 3), 500, .8)
			g.shrink(g.between(25_000, 90_000))
			for j, m := 0, g.between(1, 4); j < m; j++ {
				g.loop(g.between(1, 4), 500, .8)
			}
		}
	default:
		coding(nil)
	}
	g.perturb(name)
	return g.s
}

// perturb adds the faults a scenario studies to a generated session.
func (g *gen) perturb(name string) {
	r, reqs := g.r, g.s.Reqs
	bias := math.Exp(.15 * r.NormFloat64())
	bound, down, until := false, uint32(0), 0
	switch name {
	case "11-missing-price":
		g.s.Unpriced = 1 << r.IntN(4)
	case "18-out-of-order":
		g.s.Lag = 1 + r.IntN(4)
	}
	if name == "05-coding-agent" && r.Float64() < .1 {
		g.s.Deny = 1 << r.IntN(3)
	}
	for i := range reqs {
		q := &reqs[i]
		switch name {
		case "09-concurrent-users":
			q.Evict = q.Evict || i > 0 && r.Float64() < .01
		case "10-failures":
			if i >= until {
				down = 0
				if r.Float64() < .03 {
					down, until = 1<<r.IntN(4), i+1+r.IntN(8)
				}
			}
			q.Down = down
		case "13-bad-estimates":
			q.Est = bias * math.Exp(.10*r.NormFloat64())
		case "19-memory-loss":
			q.Evict = q.Evict || i > 0 && r.Float64() < .05
		case "20-non-portable":
			if !q.Tool {
				bound = r.Float64() < .4
			}
			if q.Parent >= 0 && q.LCP*2 < reqs[q.Parent].In {
				bound = false
			}
			q.Bound = bound && q.Parent >= 0
		}
	}
}

func ti(s string) int     { v, err := strconv.Atoi(s); check(err); return v }
func tf(s string) float64 { v, err := strconv.ParseFloat(s, 64); check(err); return v }

func check(err error) {
	if err != nil {
		panic(err)
	}
}

// loadTrace reads extracted trace features. A subagent's stream is a session of
// its own, as upstream routes it, and shares no cache with the others. The traces do not mark user
// instructions: a request that starts within gap seconds of its parent's end
// is taken as a tool turn.
func loadTrace(path string, reserve int, gap float64) []Session {
	f, err := os.Open(path)
	check(err)
	defer f.Close()
	z, err := gzip.NewReader(f)
	check(err)
	c := csv.NewReader(z)
	c.ReuseRecord = true
	_, err = c.Read()
	check(err)
	var out []Session
	var place, home []int // a trace request's index in its stream, and the stream
	at := map[string]int{}
	trace := ""
	for {
		row, err := c.Read()
		if err == io.EOF {
			return out
		}
		check(err)
		if row[0] != trace {
			trace, place, home = string([]byte(row[0])), place[:0], home[:0]
			clear(at)
		}
		id := row[0] + "/" + row[1]
		k, ok := at[id]
		if !ok {
			k = len(out)
			at[id] = k
			out = append(out, Session{ID: id})
		}
		s := &out[k]
		q := Request{T: tf(row[3]), Dur: tf(row[4]), In: ti(row[5]), Out: ti(row[6]), Reserve: reserve, Est: 1, Parent: -1}
		if p := ti(row[7]); p >= 0 && home[p] == k {
			q.Parent, q.LCP = place[p], ti(row[8])
			p := s.Reqs[q.Parent]
			q.Tool = q.T-(p.T+p.Dur) <= gap && q.LCP*2 >= p.In
		}
		place, home = append(place, len(s.Reqs)), append(home, k)
		s.Reqs = append(s.Reqs, q)
	}
}

// devSession assigns 30% of trace sessions to development by hashed id.
func devSession(id string) bool {
	h := fnv.New32a()
	h.Write([]byte("actr-split-v1/" + id))
	return h.Sum32()%10 < 3
}
