package algorithms

import (
	"math/rand/v2"

	. "actr/src/actr"
)

// Spec names a policy and how to start one for a session.
type Spec struct {
	Name string
	Par  Params
	New  func(e *Env, par Params, seed uint64) Policy
}

// Specs lists the policies in the study's order. tuned replaces the parameters
// of the policies it names.
func Specs(tuned map[string]Params) []Spec {
	util := func(e *Env, par Params, _ uint64) Policy { return NewUtility(e, par) }
	list := []Spec{
		{"A-stateless", Params{}, func(e *Env, _ Params, _ uint64) Policy { return stateless{Env: e} }},
		{"B-widest", Params{}, func(e *Env, _ Params, _ uint64) Policy { return &tiered{Env: e} }},
		{"C-recent", Params{}, func(e *Env, _ Params, _ uint64) Policy { return &tiered{Env: e, recent: true} }},
		{"D-minfit", Params{}, func(e *Env, _ Params, _ uint64) Policy { return minfit{Env: e} }},
		{"E-cost", Params{}, func(e *Env, _ Params, _ uint64) Policy { return mincost{Env: e} }},
		{"F-hysteresis", Params{K: 4, Dwell: 8, Low: .7}, func(e *Env, par Params, _ uint64) Policy {
			return &hysteresis{Env: e, Params: par, since: par.Dwell, last: -1, scale: 1}
		}},
		{"G-rolling", Params{K: 4}, func(e *Env, par Params, _ uint64) Policy { return &rolling{Env: e, Params: par} }},
		{"H-quantile", Params{Q: .5}, func(e *Env, par Params, _ uint64) Policy { return &quantile{Env: e, Params: par, level: par.Q} }},
		{"I-utility", Params{}, util},
		{"J-utility+risk", Params{Loss: .5, Forecast: "curve"}, util},
		{"K-confident", Params{Loss: .5, Forecast: "session", Weight: 32, Z: 1}, util},
		{"L-selective", Params{Loss: .5, Forecast: "rich", Gate: true}, util},
		{"M-hybrid", Params{Loss: .5, Forecast: "rich", Whole: true, Gate: true, After: 10}, util},
		{"O-netloss", Params{Loss: .5, Forecast: "curve", Net: true, After: 70}, util},
		{"J*-foresight", Params{Loss: .5, Forecast: "truth"}, util},
		{"M*-foresight", Params{Loss: .5, Forecast: "truth", Whole: true, After: 10}, util},
		{"x-payback", Params{}, func(e *Env, _ Params, _ uint64) Policy { return &payback{Env: e} }},
		{"x-resample", Params{Q: .5, Loss: .5}, func(e *Env, par Params, seed uint64) Policy {
			return &resample{Env: e, Params: par, rng: rand.New(rand.NewPCG(seed, 7))}
		}},
		{"x-release", Params{Loss: .5, Weight: 32}, func(e *Env, par Params, _ uint64) Policy { return &release{Env: e, Params: par} }},
	}
	for i := range list {
		if par, ok := tuned[list[i].Name]; ok {
			list[i].Par = par
		}
	}
	return list
}
