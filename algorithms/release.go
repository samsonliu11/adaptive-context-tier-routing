package algorithms

import (
	"math"

	. "actr/src/actr"
)

// release is the policy v0.1 proposed and rejected: it leaves a tier once the
// excess paid for staying reaches a multiple of the cost of moving. It is kept
// for comparison on the new data, with v0.1's tuned values.
type release struct {
	*Env
	Params
	Loops
	acct      [MaxModels]float64 // excess paid since the candidate last could not serve
	left, ret int16
	away      bool
}

const (
	relTrust    = .5  // share of the net cost to pay before moving when the forecast agrees
	relHorizon  = 200 // cap on the forecast of remaining requests
	relFriction = .05
)

func (p *release) risk(o *Obs, m int) float64 {
	if !p.Lock || p.Loss == 0 {
		return 0
	}
	return p.Loss * p.Risk.Session(&p.Loops, p.Weight, p.Models[m].Window-o.Est-o.Reserve)
}

func (p *release) Choose(o *Obs) int {
	p.Begin(o)
	mask, loop := o.Feasible&p.Known, p.Requests()
	if !Has(o.Feasible, o.Held) {
		if mask == 0 {
			return p.Widest(o.Feasible)
		}
		best, cost := -1, math.Inf(1)
		for m := range p.Models {
			if Has(mask, m) {
				if c := p.Models[m].Rewrite(o.Est, o.Cov[m]) + loop*p.Models[m].Warm(o.Est) + p.risk(o, m); c < cost {
					best, cost = m, c
				}
			}
		}
		return best
	}
	if !Has(p.Known, o.Held) {
		return o.Held
	}
	held := &p.Models[o.Held]
	heldWarm, heldRisk := held.Warm(o.Est), p.risk(o, o.Held)
	cold := held.Rewrite(o.Est, o.Cov[o.Held])
	horizon := min(float64(max(p.Total, LoopPrior)), relHorizon)
	back := (float64(p.ret) + .9) / (float64(p.left) + 3)
	best, value := o.Held, 0.0
	for m := range p.Models {
		if m == o.Held || !Has(mask, m) {
			continue
		}
		rate, risk := heldWarm-p.Models[m].Warm(o.Est), heldRisk-p.risk(o, m)
		move := p.Models[m].Rewrite(o.Est, o.Cov[m]) - cold + relFriction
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
		theta := 1 / relTrust
		if horizon*net >= move {
			theta = relTrust
		}
		if p.acct[m] < theta*move {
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
	p.See(o)
	if o.Held >= 0 && m != o.Held {
		p.acct = [MaxModels]float64{}
		if p.Models[m].Window < p.Models[o.Held].Window {
			p.left++
			p.away = true
		} else if p.away {
			p.ret++
			p.away = false
		}
	}
	if !Has(p.Known, m) {
		return
	}
	paid := p.Models[m].Cost(in, read, out)
	for n := range p.Models {
		if n == m || !Has(p.Known, n) {
			continue
		}
		if o.Est+o.Reserve > p.Models[n].Window {
			p.acct[n] = 0
			continue
		}
		p.acct[n] = max(0, p.acct[n]+paid-p.Models[n].Cost(in, read, out))
	}
}
