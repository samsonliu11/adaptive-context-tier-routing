// Package algorithms implements the compared context-tier policies A to M.
// The offline oracle, N, needs the whole session and lives in the simulator.
package algorithms

import (
	"math"
	"slices"

	. "actr/src/actr"
)

type none struct{}

func (none) Served(*Obs, int, int, int, int) {}

// Stateless is A, main without a session tier: the cheapest eligible candidate
// by list price, decided afresh.
type stateless struct {
	none
	*Env
}

func (p stateless) Choose(o *Obs) int { return p.Blind(o.Feasible, o.Est) }

// tiered is B, the widest-served tier of PR #9261, or with recent set C, the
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
	pick := p.Blind(o.Feasible, o.Est)
	if p.Models[pick].Window >= p.tier {
		return pick
	}
	if mask := Holding(p.Models, o.Feasible, p.tier); mask != 0 {
		return p.Blind(mask, o.Est)
	}
	return pick
}

func (p *tiered) Served(_ *Obs, m, _, _, _ int) {
	if w := p.Models[m].Window; p.recent || w > p.tier {
		p.tier = w
	}
}

// minfit is D: the smallest window that holds the request.
type minfit struct {
	none
	*Env
}

func (p minfit) Choose(o *Obs) int {
	best := -1
	for m := range p.Models {
		if Has(o.Feasible, m) && (best < 0 || p.Models[m].Window < p.Models[best].Window) {
			best = m
		}
	}
	return best
}

// mincost is E: the lowest estimated cost of this request alone, cache included.
type mincost struct {
	none
	*Env
}

func (p mincost) Choose(o *Obs) int {
	mask := o.Feasible & p.Known
	if mask == 0 {
		return p.Blind(o.Feasible, o.Est)
	}
	best, cost := -1, math.Inf(1)
	for m := range p.Models {
		if Has(mask, m) {
			if c := p.Models[m].Cost(o.Est, o.Cov[m], OutPerReq); c < cost {
				best, cost = m, c
			}
		}
	}
	return best
}

// hysteresis is F: demote after K consecutive requests that fill at most Low
// of a cheaper window, and not within Dwell requests of a switch. With Adapt,
// every return to a wider tier doubles the run it asks for, up to eightfold.
type hysteresis struct {
	*Env
	Params
	run         [MaxModels]int
	since, last int
	scale       int
}

func (p *hysteresis) Choose(o *Obs) int {
	if !Has(o.Feasible, o.Held) {
		return p.Blind(o.Feasible, o.Est)
	}
	if p.since < p.Dwell {
		return o.Held
	}
	var mask uint32 = 1 << o.Held
	for m := range p.Models {
		if Has(o.Feasible&p.Known, m) && p.run[m] >= p.K*p.scale {
			mask |= 1 << m
		}
	}
	return p.Blind(mask, o.Est)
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
		if p.Adapt && p.last >= 0 && p.Models[m].Window > p.Models[p.last].Window {
			p.scale = min(p.scale*2, 8)
		}
		p.since, p.last = 0, m
	}
}

// rolling is G: hold the largest demand of the last K requests.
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
	if mask := Holding(p.Models, o.Feasible, need+o.Reserve); mask != 0 {
		return p.Blind(mask, o.Est)
	}
	return p.Blind(o.Feasible, o.Est)
}

func (p *rolling) Served(o *Obs, _, _, _, _ int) {
	if !o.Aux {
		p.ring[p.n%p.K] = o.Est
		p.n++
	}
}

// quantile is H: reserve the Q-quantile of a loop's growth above the request.
// With Adapt the level follows the session: it rises when a loop outgrew the
// reserve and falls when one did not (adaptive conformal inference).
type quantile struct {
	*Env
	Params
	Loops
	level         float64
	reserved, est int
}

func (p *quantile) Choose(o *Obs) int {
	n := p.N
	p.Begin(o)
	if p.Adapt && p.N > n && p.est > 0 {
		miss := 0.0
		if int(p.Growth[(p.N-1)%8]) > p.reserved {
			miss = 1
		}
		p.level = min(max(p.level+.05*(miss-(1-p.Q)), .05), .99)
	}
	q := p.Q
	if p.Adapt {
		q = p.level
	}
	p.reserved, p.est = p.Headroom(p.Risk.Growth, q), o.Est
	if mask := Holding(p.Models, o.Feasible, o.Est+o.Reserve+p.reserved); mask != 0 {
		return p.Blind(mask, o.Est)
	}
	return p.Widest(o.Feasible)
}

func (p *quantile) Served(o *Obs, _, _, _, _ int) { p.See(o) }

// payback is upstream's EvaluateCacheSwitch rule with its default three
// remaining turns: the proposed switch must save more than it rewrites.
type payback struct {
	*Env
	model, in, read, out int
	at                   float64
	seen                 bool
}

func (p *payback) Choose(o *Obs) int {
	next := p.Blind(o.Feasible, o.Est)
	if !Has(o.Feasible, o.Held) || next == o.Held {
		return next
	}
	if !p.seen || p.model != o.Held || !Has(p.Known, o.Held) || !Has(p.Known, next) {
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
	if !o.Aux {
		p.model, p.in, p.read, p.out, p.at, p.seen = m, in, read, out, o.Now, true
	}
}

// recent counts model changes among the last four instructions.
type recent struct {
	hist  [4]int8
	since int
}

func (h *recent) flaps() int {
	n := 0
	for i := 1; i < 4; i++ {
		if h.hist[i] >= 0 && h.hist[i-1] >= 0 && h.hist[i] != h.hist[i-1] {
			n++
		}
	}
	return n
}

func (h *recent) see(m int) {
	if h.hist[3] == int8(m) {
		h.since++
	} else {
		h.since = 0
	}
	copy(h.hist[:], h.hist[1:])
	h.hist[3] = int8(m)
}

func (h *recent) used(m int) bool { return slices.Contains(h.hist[:], int8(m)) }
