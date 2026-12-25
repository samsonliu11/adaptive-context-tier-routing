package main

import (
	"math"
	"math/bits"
	"math/rand/v2"
	"slices"
)

const maxModels = 32

// Upstream's session-policy constants (pkg/sessionpolicy/policy.go,
// main 56168028e): new and output tokens per request, prefill rate and the
// USD value of a second.
const (
	newPerReq     = 1500
	outPerReq     = 600
	prefillPerSec = 20_000
	usdPerSec     = 0.002
	loopPrior     = 5
	loopWeight    = 4
)

// Env is what a policy may know that does not change within a session.
type Env struct {
	Models []Model
	Known  uint32 // candidates with a configured price
	Lock   bool   // tool loops stay on the model that started them
	Prior  Prior
}

// Prior describes a tool loop's prompt growth on development data: quantile
// points, and the share of loops that grow by more than 1024<<i tokens.
type Prior struct {
	Growth []int     `json:"growth"`
	Tail   []float64 `json:"tail"`
}

// exceeds interpolates Tail at room tokens.
func (p *Prior) exceeds(room int) float64 {
	if len(p.Tail) == 0 {
		return 0
	}
	if room < 1024 {
		x := float64(max(room, 0)) / 1024
		return 1 - x*(1-p.Tail[0])
	}
	x := math.Log2(float64(room) / 1024)
	i := int(x)
	if i >= len(p.Tail)-1 {
		return p.Tail[len(p.Tail)-1]
	}
	return p.Tail[i] + (x-float64(i))*(p.Tail[i+1]-p.Tail[i])
}

// Obs is everything a policy sees of one request. It has no field for the
// request's true size, its output or anything later.
type Obs struct {
	Now          float64
	Est, Reserve int
	Tool         bool
	Held         int    // model serving this conversation, -1 for none
	Feasible     uint32 // candidates that pass every hard constraint
	Cov          [maxModels]int
	Aux          bool // client housekeeping or compaction, outside the conversation's turns
	Expired      bool // the session was idle past the router memory's lifetime
}

// Policy decides one session's requests. Choose is not asked about a request
// that a lock binds; Served reports every completed one.
type Policy interface {
	Choose(o *Obs) int
	Served(o *Obs, m, in, read, out int)
}

// Params are the tunable policy parameters.
type Params struct {
	K, Dwell int     // hysteresis run and dwell; rolling window length
	Low, Q   float64 // hysteresis occupancy; quantile level
	Lambda   float64 // trust in the forecast
	Loss     float64 // USD the operator puts on a loop that outgrows its window
	Weight   float64 // loops the growth prior counts for
	Horizon  float64 // cap on the forecast of remaining requests
	Ret      float64 // probability of coming back; 0 estimates it, negative ignores it
	Friction float64 // USD charged to every voluntary switch

	NoAcct, NoNet, NoForecast bool // ablations
}

func (e *Env) has(mask uint32, m int) bool { return m >= 0 && mask>>m&1 == 1 }

// blind is the cheapest candidate of mask by list price, ignoring caches. A
// candidate without a price ranks at the median of the priced ones.
func (e *Env) blind(mask uint32, in int) int {
	var known [maxModels]float64
	n := 0
	for m := range e.Models {
		if e.has(e.Known, m) {
			known[n] = e.Models[m].List(in, outPerReq)
			n++
		}
	}
	median := 0.0
	if n > 0 {
		slices.Sort(known[:n])
		median = known[n/2]
	}
	best, cost := -1, math.Inf(1)
	for m := range e.Models {
		if !e.has(mask, m) {
			continue
		}
		c := median
		if e.has(e.Known, m) {
			c = e.Models[m].List(in, outPerReq)
		}
		if c < cost || c == cost && e.Models[m].Window < e.Models[best].Window {
			best, cost = m, c
		}
	}
	return best
}

// atLeast keeps the candidates of mask whose window holds tokens.
func (e *Env) atLeast(mask uint32, tokens int) uint32 {
	for m := range e.Models {
		if e.Models[m].Window < tokens {
			mask &^= 1 << m
		}
	}
	return mask
}

func (e *Env) widest(mask uint32) int {
	best := -1
	for m := range e.Models {
		if e.has(mask, m) && (best < 0 || e.Models[m].Window > e.Models[best].Window) {
			best = m
		}
	}
	return best
}

// warm is the steady cost of one more request of size in on a warm cache.
func (e *Env) warm(m, in int) float64 {
	return e.Models[m].Cost(in, max(in-newPerReq, 0), outPerReq)
}

type none struct{}

func (none) Served(*Obs, int, int, int, int) {}

// stateless is main without a session tier: the cheapest eligible candidate
// by list price, decided afresh.
type stateless struct {
	none
	*Env
}

func (p stateless) Choose(o *Obs) int { return p.blind(o.Feasible, o.Est) }

// tiered is A, the widest-served tier of PR #9261, or with recent set B, the
// most recently served one.
type tiered struct {
	*Env
	recent bool
	tier   int
}

func (p *tiered) Choose(o *Obs) int {
	if o.Expired {
		p.tier = 0
	}
	pick := p.blind(o.Feasible, o.Est)
	if p.Models[pick].Window >= p.tier {
		return pick
	}
	if held := p.atLeast(o.Feasible, p.tier); held != 0 {
		return p.blind(held, o.Est)
	}
	return pick
}

func (p *tiered) Served(_ *Obs, m, _, _, _ int) {
	if w := p.Models[m].Window; p.recent || w > p.tier {
		p.tier = w
	}
}

// minfit is C: the smallest window that holds the request.
type minfit struct {
	none
	*Env
}

func (p minfit) Choose(o *Obs) int {
	best := -1
	for m := range p.Models {
		if p.has(o.Feasible, m) && (best < 0 || p.Models[m].Window < p.Models[best].Window) {
			best = m
		}
	}
	return best
}

// mincost is D: the lowest estimated cost of this request alone, cache included.
type mincost struct {
	none
	*Env
}

func (p mincost) Choose(o *Obs) int {
	mask := o.Feasible & p.Known
	if mask == 0 {
		return p.blind(o.Feasible, o.Est)
	}
	best, cost := -1, math.Inf(1)
	for m := range p.Models {
		if p.has(mask, m) {
			if c := p.Models[m].Cost(o.Est, o.Cov[m], outPerReq); c < cost {
				best, cost = m, c
			}
		}
	}
	return best
}

// payback is upstream's EvaluateCacheSwitch rule with its default three
// remaining turns: the proposed switch must save more than it rewrites.
type payback struct {
	*Env
	model, in, read, out int
	at                   float64
	seen                 bool
}

func (p *payback) Choose(o *Obs) int {
	next := p.blind(o.Feasible, o.Est)
	if !p.has(o.Feasible, o.Held) || next == o.Held {
		return next
	}
	if !p.seen || p.model != o.Held || !p.has(p.Known, o.Held) || !p.has(p.Known, next) {
		return o.Held
	}
	cur, prop := &p.Models[o.Held], &p.Models[next]
	costCur, costProp := cur.Cost(p.in, p.read, p.out), prop.Cost(p.in, p.read, p.out)
	switch {
	case o.Now-p.at >= 300, costProp >= costCur, 3*(costCur-costProp) >= prop.Rewrite(p.in, 0):
		return next
	}
	return o.Held
}

func (p *payback) Served(o *Obs, m, in, read, out int) {
	if o.Aux {
		return
	}
	p.model, p.in, p.read, p.out, p.at, p.seen = m, in, read, out, o.Now, true
}

// loops tracks the session's recent instructions in a bounded ring.
type loops struct {
	growth, length [8]int32
	n              int
	start, peak    int32
	cur            int32
	total          int32
}

// begin files the loop before o, if o starts a new one. Policies call it before
// they decide, so that the loop just finished informs the decision.
func (l *loops) begin(o *Obs) {
	if o.Tool || o.Aux || l.cur == 0 {
		return
	}
	l.growth[l.n%8], l.length[l.n%8], l.cur = l.peak-l.start, l.cur, 0
	l.n++
}

func (l *loops) see(o *Obs) {
	if o.Aux {
		return
	}
	l.begin(o)
	if !o.Tool {
		l.start, l.peak, l.cur = int32(o.Est), int32(o.Est), 0
	}
	l.peak = max(l.peak, int32(o.Est))
	l.cur++
	l.total++
}

func (l *loops) requests() float64 {
	sum, n := float64(loopPrior*loopWeight), float64(loopWeight)
	for _, v := range l.length[:min(l.n, 8)] {
		sum += float64(v)
		n++
	}
	return sum / n
}

// headroom is the q-quantile of loop growth over the session's loops and the
// development prior's points.
func (l *loops) headroom(prior []int, q float64) int {
	var buf [32]int
	pool := buf[:0]
	pool = append(pool, prior[:min(len(prior), 16)]...)
	for _, v := range l.growth[:min(l.n, 8)] {
		pool = append(pool, int(v))
	}
	if len(pool) == 0 {
		return 0
	}
	slices.Sort(pool)
	return pool[min(int(math.Ceil(q*float64(len(pool))))-1, len(pool)-1)]
}

// overflow estimates the chance that the loop starting now outgrows room
// tokens: the share among the session's recent loops, shrunk towards the
// development prior, which counts as weight loops.
func (l *loops) overflow(prior *Prior, weight float64, room int) float64 {
	over, n := weight*prior.exceeds(room), weight+float64(min(l.n, 8))
	for _, v := range l.growth[:min(l.n, 8)] {
		if int(v) > room {
			over++
		}
	}
	if n == 0 {
		return 0
	}
	return over / n
}

// risk prices that chance for a request bound to m while the loop lasts.
func (p *Params) risk(e *Env, l *loops, o *Obs, m int) float64 {
	if !e.Lock || p.Loss == 0 {
		return 0
	}
	return p.Loss * l.overflow(&e.Prior, p.Weight, e.Models[m].Window-o.Est-o.Reserve)
}

// utility is upstream's session-policy utility with equal success rates for
// every candidate, so only its cost terms rank them. Upstream has no window
// term; a positive Loss adds one.
type utility struct {
	*Env
	Params
	loops
	hist  [4]int8 // models of the last four instructions, -1 for none
	since int
}

// price is a candidate's disutility: upstream's token, cache, latency,
// friction and flap terms, plus the overflow risk.
func (p *utility) price(o *Obs, m int) float64 {
	mod, prefix := &p.Models[m], max(o.Est-newPerReq, 0)
	u := p.requests()*p.warm(m, o.Est) + mod.Rewrite(prefix, o.Cov[m]) + p.risk(p.Env, &p.loops, o, m)
	u += usdPerSec * float64(prefix-min(o.Cov[m], prefix)) / prefillPerSec
	if o.Held >= 0 && m != o.Held {
		u += .05
		if mod.Vendor == p.Models[o.Held].Vendor {
			u -= .03
		}
		if slices.Contains(p.hist[:], int8(m)) {
			u += .02
		}
	}
	return u
}

func (p *utility) Choose(o *Obs) int {
	p.begin(o)
	mask := o.Feasible & p.Known
	if mask == 0 || p.has(o.Feasible, o.Held) && !p.has(p.Known, o.Held) {
		if p.has(o.Feasible, o.Held) {
			return o.Held
		}
		return p.blind(o.Feasible, o.Est)
	}
	best, cost := -1, math.Inf(1)
	for m := range p.Models {
		if p.has(mask, m) {
			if c := p.price(o, m); c < cost {
				best, cost = m, c
			}
		}
	}
	if !p.has(mask, o.Held) || best == o.Held {
		return best
	}
	switches := 0
	for i := 1; i < 4; i++ {
		if p.hist[i] >= 0 && p.hist[i-1] >= 0 && p.hist[i] != p.hist[i-1] {
			switches++
		}
	}
	if p.since < 1 || switches >= 2 || p.price(o, o.Held)-cost < .02 {
		return o.Held
	}
	return best
}

func (p *utility) Served(o *Obs, m, _, _, _ int) {
	p.see(o)
	if !o.Tool && !o.Aux {
		if p.hist[3] == int8(m) {
			p.since++
		} else {
			p.since = 0
		}
		copy(p.hist[:], p.hist[1:])
		p.hist[3] = int8(m)
	}
}

// hysteresis is E: demote after K consecutive requests that fill at most Low
// of a cheaper window, and not within Dwell requests of a switch.
type hysteresis struct {
	*Env
	Params
	run         [maxModels]int
	since, last int
}

func (p *hysteresis) Choose(o *Obs) int {
	if !p.has(o.Feasible, o.Held) {
		return p.blind(o.Feasible, o.Est)
	}
	if p.since < p.Dwell {
		return o.Held
	}
	var mask uint32 = 1 << o.Held
	for m := range p.Models {
		if p.has(o.Feasible&p.Known, m) && p.run[m] >= p.K {
			mask |= 1 << m
		}
	}
	return p.blind(mask, o.Est)
}

func (p *hysteresis) Served(o *Obs, m, _, _, _ int) {
	if o.Aux {
		return
	}
	for n := range p.Models {
		if float64(o.Est+o.Reserve) <= p.Low*float64(p.Models[n].Window) {
			p.run[n]++
		} else {
			p.run[n] = 0
		}
	}
	p.since++
	if m != p.last {
		p.since, p.last = 0, m
	}
}

// rolling is F: hold the largest demand of the last K requests.
type rolling struct {
	*Env
	Params
	ring [32]int
	n    int
}

func (p *rolling) Choose(o *Obs) int {
	need := o.Est
	for _, v := range p.ring[:min(p.n, p.K)] {
		need = max(need, v)
	}
	if mask := p.atLeast(o.Feasible, need+o.Reserve); mask != 0 {
		return p.blind(mask, o.Est)
	}
	return p.blind(o.Feasible, o.Est)
}

func (p *rolling) Served(o *Obs, _, _, _, _ int) {
	if !o.Aux {
		p.ring[p.n%p.K] = o.Est
		p.n++
	}
}

// quantile is G: reserve the Q-quantile of a loop's growth above the request.
type quantile struct {
	*Env
	Params
	loops
}

func (p *quantile) Choose(o *Obs) int {
	p.begin(o)
	if mask := p.atLeast(o.Feasible, o.Est+o.Reserve+p.headroom(p.Prior.Growth, p.Q)); mask != 0 {
		return p.blind(mask, o.Est)
	}
	return p.widest(o.Feasible)
}

func (p *quantile) Served(o *Obs, _, _, _, _ int) { p.see(o) }

// voc is H: selective value of computation, after Jev-BAH. A cheap upper
// bound on what leaving the held model could save decides whether to resample
// futures at all; it moves only if a pessimistic quantile of the net saving
// is positive.
type voc struct {
	*Env
	Params
	loops
	rng   *rand.Rand
	spent int
}

const vocLoops = 8

func (p *voc) Choose(o *Obs) int {
	p.begin(o)
	if !p.has(o.Feasible, o.Held) || !p.has(p.Known, o.Held) {
		if p.has(o.Feasible, o.Held) {
			return o.Held
		}
		return p.widestSafe(o)
	}
	best, value := o.Held, 0.0
	for m := range p.Models {
		if m == o.Held || !p.has(o.Feasible&p.Known, m) {
			continue
		}
		rate := p.warm(o.Held, o.Est) - p.warm(m, o.Est)
		once := p.Models[m].Rewrite(o.Est, o.Cov[m]) - p.Models[o.Held].Rewrite(o.Est, o.Cov[o.Held])
		if rate <= 0 || rate*p.requests()*vocLoops <= once {
			continue
		}
		p.spent++
		if v := p.resample(o, m, rate, once); v > value {
			best, value = m, v
		}
	}
	return best
}

func (p *voc) widestSafe(o *Obs) int {
	if mask := p.atLeast(o.Feasible, o.Est+o.Reserve+p.headroom(p.Prior.Growth, .9)); mask != 0 {
		return p.blind(mask, o.Est)
	}
	return p.widest(o.Feasible)
}

func (p *voc) resample(o *Obs, m int, rate, once float64) float64 {
	var draws [64]float64
	n := min(p.loops.n, 8)
	back := p.Models[o.Held].Rewrite(o.Est, 0)
	for d := range draws {
		size, net := o.Est, -once
		for range vocLoops {
			length, growth := loopPrior, 0
			if k := p.rng.IntN(n + 4); k < n {
				length, growth = int(p.length[k]), int(p.loops.growth[k])
			} else if len(p.Prior.Growth) > 0 {
				growth = p.Prior.Growth[p.rng.IntN(len(p.Prior.Growth))]
			}
			size += growth
			if size+o.Reserve > p.Models[m].Window {
				net -= back
				if p.Lock {
					net -= p.Loss
				}
				break
			}
			net += rate * float64(length)
			if p.rng.IntN(4) == 0 {
				break
			}
		}
		draws[d] = net
	}
	slices.Sort(draws[:])
	return draws[int(p.Q*float64(len(draws)))]
}

func (p *voc) Served(o *Obs, _, _, _, _ int) { p.see(o) }

// release is I, the proposed policy: risk-priced, regret-bounded release of a
// context tier. It acts only where no lock binds the turn.
//
// Up: at once when the held model cannot serve the request, or when the
// overflow risk avoided over the coming loop is worth more than the move.
//
// Down: when the loop's saving exceeds the overflow risk it adds, and the
// excess already paid for staying has reached theta times the net cost of
// moving. The forecast sets only theta, Lambda or 1/Lambda, so a wrong one
// costs a bounded factor.
type release struct {
	*Env
	Params
	loops
	acct      [maxModels]float64 // excess paid since the candidate last could not serve
	left, ret int16
	away      bool
}

func (p *release) Choose(o *Obs) int {
	p.begin(o)
	mask, loop := o.Feasible&p.Known, p.requests()
	if !p.has(o.Feasible, o.Held) {
		if mask == 0 {
			return p.widest(o.Feasible)
		}
		best, cost := -1, math.Inf(1)
		for m := range p.Models {
			if p.has(mask, m) {
				if c := p.Models[m].Rewrite(o.Est, o.Cov[m]) + loop*p.warm(m, o.Est) + p.risk(p.Env, &p.loops, o, m); c < cost {
					best, cost = m, c
				}
			}
		}
		return best
	}
	if !p.has(p.Known, o.Held) {
		return o.Held
	}
	held := &p.Models[o.Held]
	heldWarm, heldRisk := p.warm(o.Held, o.Est), p.risk(p.Env, &p.loops, o, o.Held)
	cold := held.Rewrite(o.Est, o.Cov[o.Held])
	if p.NoNet {
		cold = 0
	}
	horizon := min(float64(max(p.total, loopPrior)), p.Horizon)
	back := max(p.Ret, 0)
	if p.Ret == 0 {
		back = (float64(p.ret) + .9) / (float64(p.left) + 3)
	}
	best, value := o.Held, 0.0
	for m := range p.Models {
		if m == o.Held || !p.has(mask, m) {
			continue
		}
		rate, risk := heldWarm-p.warm(m, o.Est), heldRisk-p.risk(p.Env, &p.loops, o, m)
		move := p.Models[m].Rewrite(o.Est, o.Cov[m]) - cold + p.Friction
		if risk > 0 {
			if v := loop*rate + risk - move; v > value {
				best, value = m, v
			}
			continue
		}
		net := rate + risk/loop // the risk recurs with every loop
		if net <= 0 {
			continue
		}
		move += back * held.Rewrite(o.Est, 0)
		pays, theta := horizon*net >= move, 1.0
		if !p.NoForecast {
			theta = 1 / p.Lambda
			if pays {
				theta = p.Lambda
			}
		}
		if p.NoAcct && !pays || !p.NoAcct && p.acct[m] < theta*move {
			continue
		}
		if v := horizon*net - move; v > value {
			best, value = m, v
		}
	}
	return best
}

func (p *release) Served(o *Obs, m, in, read, out int) {
	if o.Aux {
		return
	}
	p.see(o)
	if o.Held >= 0 && m != o.Held {
		p.acct = [maxModels]float64{}
		if p.Models[m].Window < p.Models[o.Held].Window {
			p.left++
			p.away = true
		} else if p.away {
			p.ret++
			p.away = false
		}
	}
	if !p.has(p.Known, m) {
		return
	}
	paid := p.Models[m].Cost(in, read, out)
	for n := range p.Models {
		if n == m || !p.has(p.Known, n) {
			continue
		}
		if o.Est+o.Reserve > p.Models[n].Window {
			p.acct[n] = 0
			continue
		}
		p.acct[n] = max(0, p.acct[n]+paid-p.Models[n].Cost(in, read, out))
	}
}

// Spec names a policy and how to start one for a session.
type Spec struct {
	Name string
	Par  Params
	New  func(e *Env, par Params, seed uint64) Policy
}

func specs(tuned map[string]Params) []Spec {
	list := []Spec{
		{"0-stateless", Params{}, func(e *Env, _ Params, _ uint64) Policy { return stateless{Env: e} }},
		{"A-widest", Params{}, func(e *Env, _ Params, _ uint64) Policy { return &tiered{Env: e} }},
		{"B-recent", Params{}, func(e *Env, _ Params, _ uint64) Policy { return &tiered{Env: e, recent: true} }},
		{"C-minfit", Params{}, func(e *Env, _ Params, _ uint64) Policy { return minfit{Env: e} }},
		{"D-mincost", Params{}, func(e *Env, _ Params, _ uint64) Policy { return mincost{Env: e} }},
		{"U-payback", Params{}, func(e *Env, _ Params, _ uint64) Policy { return &payback{Env: e} }},
		{"V-utility", Params{}, func(e *Env, _ Params, _ uint64) Policy {
			return newUtility(e, Params{})
		}},
		{"W-utility+risk", Params{Loss: .5, Weight: 32}, func(e *Env, par Params, _ uint64) Policy { return newUtility(e, par) }},
		{"E-hysteresis", Params{K: 4, Dwell: 8, Low: .7}, func(e *Env, par Params, _ uint64) Policy {
			return &hysteresis{Env: e, Params: par, since: par.Dwell, last: -1}
		}},
		{"F-rolling", Params{K: 4}, func(e *Env, par Params, _ uint64) Policy { return &rolling{Env: e, Params: par} }},
		{"G-quantile", Params{Q: .5}, func(e *Env, par Params, _ uint64) Policy { return &quantile{Env: e, Params: par} }},
		{"H-voc", Params{Q: .5, Loss: .5}, func(e *Env, par Params, seed uint64) Policy {
			return &voc{Env: e, Params: par, rng: rand.New(rand.NewPCG(seed, 7))}
		}},
		{"I-release", Params{Lambda: .5, Loss: .5, Weight: 32, Horizon: 200, Friction: .05}, func(e *Env, par Params, _ uint64) Policy { return &release{Env: e, Params: par} }},
	}
	for i := range list {
		if par, ok := tuned[list[i].Name]; ok {
			list[i].Par = par
		}
	}
	return list
}

func newUtility(e *Env, par Params) Policy {
	return &utility{Env: e, Params: par, hist: [4]int8{-1, -1, -1, -1}, since: 1}
}

func popcount(mask uint32) int { return bits.OnesCount32(mask) }
