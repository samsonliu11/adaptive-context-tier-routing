package algorithms

import (
	"math"
	"math/rand/v2"
	"slices"

	. "actr/src/actr"
)

// Params are the tunable policy parameters.
type Params struct {
	K, Dwell int     `json:",omitempty"` // hysteresis run and dwell; rolling window length
	Low, Q   float64 `json:",omitempty"` // hysteresis occupancy; quantile level
	Adapt    bool    `json:",omitempty"` // F, H: adapt K or Q to the session
	Loss     float64 `json:",omitempty"` // USD the operator puts on a loop that outgrows its window
	Forecast string  `json:",omitempty"` // curve, session or rich; truth is perfect foresight
	Weight   float64 `json:",omitempty"` // loops the curve counts for in the session forecast
	Z        float64 `json:",omitempty"` // a switch must win at both ends of this interval
	Span     float64 `json:",omitempty"` // loops a switch's saving is counted over
	Gate     bool    `json:",omitempty"` // compute the forecast only where it can change the choice
	Margin   float64 `json:",omitempty"` // USD a switch must win by; upstream uses 0.02
}

// Utility is upstream's session-policy utility with equal success rates for
// every candidate, so only its cost terms rank them: I. A positive Loss adds
// the one term upstream lacks, the chance that the coming tool loop outgrows
// the candidate's window: J. Z asks for a switch to hold at both ends of that
// chance's interval: K. Gate skips the forecast where no value of it can
// change the choice: L. All three together are M.
type Utility struct {
	*Env
	Params
	Loops
	recent
	Forecasts, Asked int // forecasts computed, and decisions that could have used one
}

func NewUtility(e *Env, par Params) *Utility {
	if par.Margin == 0 {
		par.Margin = .02
	}
	return &Utility{Env: e, Params: par, recent: recent{[4]int8{-1, -1, -1, -1}, 1}}
}

// price is a candidate's disutility without the overflow term: upstream's
// token, cache, latency, friction and flap terms.
func (p *Utility) price(o *Obs, m int) float64 {
	mod, prefix := &p.Models[m], max(o.Est-NewPerReq, 0)
	u := max(p.Span, 1)*p.Requests()*mod.Warm(o.Est) + mod.Rewrite(prefix, o.Cov[m])
	u += USDPerSec * float64(prefix-min(o.Cov[m], prefix)) / PrefillPerSec
	if o.Held >= 0 && m != o.Held {
		u += .05
		if mod.Vendor == p.Models[o.Held].Vendor {
			u -= .03
		}
		if p.used(m) {
			u += .02
		}
	}
	return u
}

// chance is the forecast that the coming loop outgrows candidate m.
func (p *Utility) chance(o *Obs, m int) float64 {
	room := p.Models[m].Window - o.Est - o.Reserve
	p.Forecasts++
	switch p.Forecast {
	case "truth":
		if p.Truth(room) {
			return 1
		}
		return 0
	case "session":
		return p.Risk.Session(&p.Loops, p.Weight, room)
	case "rich":
		return p.Risk.Rich(&p.Loops, o.Est, room)
	}
	return p.Risk.Curve(room)
}

func (p *Utility) Choose(o *Obs) int {
	p.Begin(o)
	mask := o.Feasible & p.Known
	if mask == 0 || Has(o.Feasible, o.Held) && !Has(p.Known, o.Held) {
		if Has(o.Feasible, o.Held) {
			return o.Held
		}
		return p.Blind(o.Feasible, o.Est)
	}
	loss := p.Loss * max(p.Span, 1)
	risky := p.Lock && p.Loss > 0
	if risky {
		p.Asked++
	}
	var base, lo, hi [MaxModels]float64
	for m := range p.Models {
		if Has(mask, m) {
			base[m] = p.price(o, m)
			lo[m], hi[m] = base[m], base[m]
			if risky {
				hi[m] += loss
			}
		}
	}
	if risky && !(p.Gate && p.settled(mask, o.Held, &lo, &hi)) {
		for m := range p.Models {
			if Has(mask, m) {
				c := p.chance(o, m)
				lo[m], hi[m] = base[m]+loss*c, base[m]+loss*c
				if p.Z > 0 {
					a, b := p.Risk.Interval(&p.Loops, c, p.Z)
					lo[m], hi[m] = base[m]+loss*a, base[m]+loss*b
				}
			}
		}
	}
	return p.pick(mask, o.Held, &lo, &hi)
}

// pick is upstream's rule: stay for one instruction after a switch, while the
// session flaps, or when the gain is under the margin. With an interval the
// gain is the smaller of the two ends.
func (p *Utility) pick(mask uint32, held int, lo, hi *[MaxModels]float64) int {
	best, cost := -1, math.Inf(1)
	for m := range p.Models {
		if Has(mask, m) {
			if c := (lo[m] + hi[m]) / 2; c < cost {
				best, cost = m, c
			}
		}
	}
	if !Has(mask, held) || best == held {
		return best
	}
	if p.since < 1 || p.flaps() >= 2 || min(lo[held]-lo[best], hi[held]-hi[best]) < p.Margin {
		return held
	}
	return best
}

// settled reports whether every forecast would give the same choice. A wider
// window never has the higher chance, so the least favourable forecasts for a
// against b are equal chances if a is as wide as b, and 1 against 0 if not.
func (p *Utility) settled(mask uint32, held int, lo, hi *[MaxModels]float64) bool {
	stay := Has(mask, held)
	if mask&(mask-1) == 0 || stay && (p.since < 1 || p.flaps() >= 2) {
		return true
	}
	for a := range p.Models {
		if !Has(mask, a) {
			continue
		}
		wins := true
		for b := range p.Models {
			if b == a || !Has(mask, b) {
				continue
			}
			lead, need := lo[b]-hi[a], 1e-12
			if p.Models[a].Window >= p.Models[b].Window {
				lead = lo[b] - lo[a]
			}
			if stay && b == held {
				need = p.Margin + 1e-12
			} else if stay && a == held {
				need = 1e-12 - p.Margin
			}
			if lead < need {
				wins = false
				break
			}
		}
		if wins {
			return true
		}
	}
	return false
}

func (p *Utility) Served(o *Obs, m, _, _, _ int) {
	p.See(o)
	if !o.Tool && !o.Aux {
		p.see(m)
	}
}

// resample is the v0.1 value-of-computation policy: a cheap bound on what
// leaving the held model could save decides whether to resample futures.
type resample struct {
	*Env
	Params
	Loops
	rng   *rand.Rand
	Spent int
}

const futureLoops = 8

func (p *resample) Choose(o *Obs) int {
	p.Begin(o)
	if Has(o.Feasible, o.Held) && !Has(p.Known, o.Held) {
		return o.Held
	}
	if !Has(o.Feasible, o.Held) {
		if mask := Holding(p.Models, o.Feasible, o.Est+o.Reserve+p.Headroom(p.Risk.Growth, .9)); mask != 0 {
			return p.Blind(mask, o.Est)
		}
		return p.Widest(o.Feasible)
	}
	best, value := o.Held, 0.0
	for m := range p.Models {
		if m == o.Held || !Has(o.Feasible&p.Known, m) {
			continue
		}
		rate := p.Models[o.Held].Warm(o.Est) - p.Models[m].Warm(o.Est)
		once := p.Models[m].Rewrite(o.Est, o.Cov[m]) - p.Models[o.Held].Rewrite(o.Est, o.Cov[o.Held])
		if rate <= 0 || rate*p.Requests()*futureLoops <= once {
			continue
		}
		p.Spent++
		if v := p.futures(o, m, rate, once); v > value {
			best, value = m, v
		}
	}
	return best
}

func (p *resample) futures(o *Obs, m int, rate, once float64) float64 {
	var draws [64]float64
	n := p.Held()
	back := p.Models[o.Held].Rewrite(o.Est, 0)
	for d := range draws {
		size, net := o.Est, -once
		for range futureLoops {
			length, growth := LoopPrior, 0
			if k := p.rng.IntN(n + 4); k < n {
				length, growth = int(p.Length[k]), int(p.Growth[k])
			} else if len(p.Risk.Growth) > 0 {
				growth = p.Risk.Growth[p.rng.IntN(len(p.Risk.Growth))]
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
	return draws[min(int(p.Q*float64(len(draws))), len(draws)-1)]
}

func (p *resample) Served(o *Obs, _, _, _, _ int) { p.See(o) }

// Counts reports forecasts computed and decisions that could have used one.
func (p *Utility) Counts() (int, int) { return p.Forecasts, p.Asked }
