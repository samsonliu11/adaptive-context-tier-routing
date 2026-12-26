package tests

import (
	"math/bits"
	"math/rand/v2"
	"runtime"
	"slices"
	"testing"

	"actr/algorithms"
	"actr/simulator"
	"actr/src/actr"
)

// Without a fitted forecast the overflow term is zero, and the policies that
// add it decide as the utility without it.
func TestNoForecastFallsBackToTheUtility(t *testing.T) {
	opt := options(t)
	opt.Risk = &actr.Risk{Client: simulator.V01}
	each(3, func(name string, s *simulator.Session, p actr.Pool) {
		want, _ := steps(s, p, spec(t, "I-utility"), opt)
		for _, n := range []string{"J-utility+risk", "L-selective", "O-netloss"} {
			got, r := steps(s, p, spec(t, n), opt)
			if !slices.Equal(got, want) || r.Violations != 0 {
				t.Errorf("%s %s: differs from I without a forecast", name, n)
			}
		}
		for _, n := range []string{"K-confident", "M-hybrid", "H-quantile", "x-release", "x-resample"} {
			if _, r := steps(s, p, spec(t, n), opt); r.Violations != 0 {
				t.Errorf("%s %s: %d violations without a forecast", name, n, r.Violations)
			}
		}
	})
}

// A request that fills the window to the last token is served; one more token
// is refused.
func TestWindowBoundary(t *testing.T) {
	p := simulator.Pools()["S-two"]
	narrow := p.Models[0].Window
	for _, c := range []struct{ over, forced int }{{-1, 0}, {0, 0}, {1, 1}} {
		s := simulator.Session{ID: "edge"}
		for i, in := range []int{50_000, narrow - 8192 + c.over} {
			s.Reqs = append(s.Reqs, simulator.Request{T: float64(5 * i), Dur: 1, In: in, Out: 500, Reserve: 8192, Est: 1, Tool: i > 0, Parent: i - 1, LCP: 50_000 * i})
		}
		got, r := steps(&s, p, spec(t, "A-stateless"), options(t))
		if r.Forced != c.forced {
			t.Errorf("%+d tokens: %d refusals, want %d (%+v)", c.over, r.Forced, c.forced, got)
		}
	}
}

// The order candidates are listed in does not decide. x-resample is left out: it
// draws its random futures candidate by candidate.
func TestCandidateOrderDoesNotMatter(t *testing.T) {
	opt := options(t)
	each(3, func(name string, s *simulator.Session, p actr.Pool) {
		n := len(p.Models)
		mirror := func(mask uint32) uint32 { return bits.Reverse32(mask) >> (32 - n) }
		turned, same := p, *s
		turned.Models = slices.Clone(p.Models)
		slices.Reverse(turned.Models)
		same.Deny, same.Unpriced, same.Reqs = mirror(s.Deny), mirror(s.Unpriced), slices.Clone(s.Reqs)
		for i := range same.Reqs {
			same.Reqs[i].Down = mirror(same.Reqs[i].Down)
		}
		for _, sp := range algorithms.Specs(nil) {
			if sp.Name == "x-resample" {
				continue
			}
			a, _ := steps(s, p, sp, opt)
			b, _ := steps(&same, turned, sp, opt)
			for i := range a {
				if a[i].Model >= 0 && p.Models[a[i].Model].Name != turned.Models[b[i].Model].Name {
					t.Errorf("%s %s %s: request %d goes elsewhere", name, p.Name, sp.Name, i)
					break
				}
			}
		}
	})
}

// A long session costs no more memory than a short one, and a policy that
// starts again in its middle still answers within the constraints.
func TestLongSessionAndRestart(t *testing.T) {
	p := simulator.Pools()["S-mono"]
	env := &actr.Env{Models: p.Models, Known: 15, Lock: true, Risk: risk(t), Truth: func() (int, int) { return 100, 2 }}
	n := 200_000
	if testing.Short() {
		n = 20_000
	}
	for _, sp := range algorithms.Specs(nil) {
		r := rand.New(rand.NewPCG(1, 2))
		pol := sp.New(env, sp.Par, 1)
		o := actr.Obs{Held: -1, Reserve: 8192}
		var before, after runtime.MemStats
		runtime.GC()
		runtime.ReadMemStats(&before)
		for i := range n {
			if i == n/2 {
				pol = sp.New(env, sp.Par, 2) // the state is lost, the held model is not
			}
			if o.Now, o.Est = o.Now+5, o.Est+r.IntN(4000); o.Est > 900_000 {
				o.Est = 20_000
			}
			o.Tool = i%6 != 0
			o.Feasible = actr.Holding(p.Models, 15, o.Est+o.Reserve)
			if o.Tool && actr.Has(o.Feasible, o.Held) {
				pol.Served(&o, o.Held, o.Est, 0, 500)
				continue
			}
			m := pol.Choose(&o)
			if !actr.Has(o.Feasible, m) {
				t.Fatalf("%s: request %d on %d, allowed %b", sp.Name, i, m, o.Feasible)
			}
			pol.Served(&o, m, o.Est, 0, 500)
			o.Held = m
		}
		runtime.GC()
		runtime.ReadMemStats(&after)
		if grown := int64(after.HeapAlloc) - int64(before.HeapAlloc); grown > 64<<10 {
			t.Errorf("%s: heap grew by %d bytes", sp.Name, grown)
		}
		runtime.KeepAlive(pol)
	}
}

// Any pool, any observation: a policy answers with an allowed candidate.
func FuzzChoice(f *testing.F) {
	f.Add(uint64(1), uint8(4), 50_000, 8192)
	f.Add(uint64(2), uint8(1), 0, 0)
	f.Add(uint64(3), uint8(31), 1<<30, 1<<20)
	f.Add(uint64(4), uint8(2), -5, 32_000)
	f.Fuzz(func(t *testing.T, seed uint64, size uint8, est, reserve int) {
		r := rand.New(rand.NewPCG(seed, 9))
		n := 1 + int(size)%actr.MaxModels
		env := &actr.Env{Lock: seed%3 != 0, Risk: risk(t), Truth: func() (int, int) { return r.IntN(200_000), 1 + r.IntN(60) }}
		if seed%5 == 0 {
			env.Risk = &actr.Risk{}
		}
		for range n {
			in := []float64{0, 1e-6, r.Float64() * 5, 1e6}[r.IntN(4)]
			env.Models = append(env.Models, actr.Model{Window: r.IntN(2_000_000), In: in, Read: in * r.Float64(), Write: in * 1.25, Out: in * 5,
				Thresh: r.IntN(3) * 100_000, MulIn: 1 + 4*r.Float64(), MulOut: 1 + r.Float64(), TTL: 300, Priced: true, Vendor: r.IntN(3)})
		}
		all := uint32(1<<uint(n) - 1)
		env.Known = r.Uint32() & all
		for _, sp := range algorithms.Specs(nil) {
			pol := sp.New(env, sp.Par, seed)
			o := actr.Obs{Held: r.IntN(n+1) - 1, Reserve: abs(reserve) % (1 << 21)}
			for i := range 12 {
				o.Now += 400 * r.Float64()
				o.Est = abs(est+i*r.IntN(60_000)) % (1 << 30)
				o.Tool, o.Aux, o.Expired = r.IntN(3) > 0, r.IntN(9) == 0, r.IntN(20) == 0
				if o.Feasible = r.Uint32() & all; o.Feasible == 0 {
					o.Feasible = 1
				}
				for m := range n {
					o.Cov[m] = r.IntN(o.Est + 1)
				}
				m := pol.Choose(&o)
				if !actr.Has(o.Feasible, m) || m >= n {
					t.Fatalf("%s: chose %d of %b", sp.Name, m, o.Feasible)
				}
				pol.Served(&o, m, o.Est, o.Cov[m], 500)
				o.Held = m
			}
		}
	})
}
