// Package tests checks the simulator and the policies against v0.1, against
// each other, and against the study's invariants.
package tests

import (
	"encoding/csv"
	"encoding/json"
	"math"
	"math/rand/v2"
	"os"
	"reflect"
	"strconv"
	"strings"
	"sync"
	"testing"

	"actr/algorithms"
	"actr/simulator"
	"actr/src/actr"
)

func risk(t testing.TB) *actr.Risk {
	b, err := os.ReadFile("../simulator/testdata/risk_v01.json")
	if err != nil {
		t.Fatal(err)
	}
	var r actr.Risk
	if err := json.Unmarshal(b, &r); err != nil {
		t.Fatal(err)
	}
	r.Coef = []float64{.1, .7, .2, .05, .02, .01, .05, .03}
	r.Tau = .5
	r.Client = simulator.V01
	for i := range 14 {
		r.Bins = append(r.Bins, actr.Bin{Upto: 512 << i >> 1, Growth: 400 * float64(int(1)<<i>>1), Requests: 1 + 3*float64(i)})
	}
	return &r
}

func options(t testing.TB) simulator.Options {
	return simulator.Options{Lock: true, Client: simulator.V01, Risk: risk(t)}
}

func start(sp algorithms.Spec) func(*actr.Env, uint64) actr.Policy {
	return func(e *actr.Env, seed uint64) actr.Policy { return sp.New(e, sp.Par, seed) }
}

func spec(t testing.TB, name string) algorithms.Spec {
	for _, s := range algorithms.Specs(nil) {
		if s.Name == name {
			return s
		}
	}
	t.Fatalf("no policy %s", name)
	return algorithms.Spec{}
}

// The port gives the numbers v0.1's own binary gave.
func TestMatchesV01(t *testing.T) {
	f, err := os.Open("../simulator/testdata/v01.csv")
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	rows, err := csv.NewReader(f).ReadAll()
	if err != nil {
		t.Fatal(err)
	}
	opt := options(t)
	for _, r := range rows[1:] {
		k, _ := strconv.Atoi(r[1])
		s := simulator.Generate(r[0], 1000, k)
		got := simulator.Run(&s, simulator.Pools()[simulator.ScenarioPool(r[0])], start(spec(t, r[2])), opt, nil)
		want, _ := strconv.ParseFloat(r[9], 64)
		counts := []int{got.Requests, got.Decisions, got.Failed, got.Forced, got.Switches, got.Oscillations}
		for i, c := range counts {
			if strconv.Itoa(c) != r[3+i] {
				t.Errorf("%s/%s %s: column %d is %d, v0.1 had %s", r[0], r[1], r[2], 3+i, c, r[3+i])
			}
		}
		if math.Abs(got.Cost-want) > 1e-6*max(want, 1) {
			t.Errorf("%s/%s %s: cost %g, v0.1 had %g", r[0], r[1], r[2], got.Cost, want)
		}
	}
}

func each(sessions int, f func(name string, s *simulator.Session, p actr.Pool)) {
	for _, name := range simulator.Scenarios {
		for k := range sessions {
			s := simulator.Generate(name, 77, k)
			f(name, &s, simulator.Pools()[simulator.ScenarioPool(name)])
		}
	}
}

func steps(s *simulator.Session, p actr.Pool, sp algorithms.Spec, opt simulator.Options) ([]simulator.Step, simulator.Result) {
	var out []simulator.Step
	r := simulator.Run(s, p, start(sp), opt, func(_ int, st simulator.Step) { out = append(out, st) })
	return out, r
}

// No policy answers outside the hard constraints, two runs agree, and nothing
// after a request changes what was decided before it.
func TestHardLimitsDeterminismAndNoFuture(t *testing.T) {
	opt := options(t)
	each(3, func(name string, s *simulator.Session, p actr.Pool) {
		cut := *s
		cut.Reqs = s.Reqs[:len(s.Reqs)/2]
		for _, sp := range algorithms.Specs(nil) {
			a, ra := steps(s, p, sp, opt)
			b, rb := steps(s, p, sp, opt)
			if ra.Violations != 0 {
				t.Errorf("%s %s: %d choices outside the hard constraints", name, sp.Name, ra.Violations)
			}
			if !reflect.DeepEqual(a, b) || ra != rb {
				t.Errorf("%s %s: two runs differ", name, sp.Name)
			}
			if strings.Contains(sp.Name, "*") || sp.Name == "x-resample" { // foresight; and a seed taken from the length
				continue
			}
			c, _ := steps(&cut, p, sp, opt)
			if len(c) > len(a) || !reflect.DeepEqual(a[:len(c)], c) {
				t.Errorf("%s %s: later requests changed earlier decisions", name, sp.Name)
			}
		}
	})
}

// Skipping the forecast where it cannot matter never changes a decision.
func TestGateChangesNoDecision(t *testing.T) {
	r := rand.New(rand.NewPCG(5, 5))
	opt := options(t)
	pools := simulator.Pools()
	var skipped, asked int
	each(6, func(name string, s *simulator.Session, _ actr.Pool) {
		for pool, p := range pools {
			for _, fc := range []string{"curve", "session", "rich"} {
				par := algorithms.Params{Loss: math.Exp(r.Float64()*9 - 5), Forecast: fc, Weight: 16, Z: float64(r.IntN(3)), Span: float64(1 + r.IntN(3))}
				sp := spec(t, "J-utility+risk")
				sp.Par = par
				a, ra := steps(s, p, sp, opt)
				sp.Par.Gate = true
				b, rb := steps(s, p, sp, opt)
				if !reflect.DeepEqual(a, b) {
					t.Fatalf("%s %s %+v: the gate changed a decision", name, pool, par)
				}
				skipped += ra.Forecasts - rb.Forecasts
				asked += ra.Forecasts
			}
		}
	})
	if skipped <= 0 {
		t.Error("the gate never skipped a forecast")
	}
	t.Logf("skipped %d of %d forecasts", skipped, asked)
}

// With refusals charged and history kept, the oracle bounds every policy.
// A prompt beyond every window is refused once and billed up to the window.
func TestOraclePricesRequestsBeyondEveryWindow(t *testing.T) {
	p := simulator.Pools()["S-two"]
	s := simulator.Session{Reqs: []simulator.Request{{Est: 1, Parent: -1, In: 2_000_000, Reserve: 1000}}}
	if got, want := simulator.Optimum(&s, p, true, .5, 100), .5+p.Models[0].Cost(p.Models[0].Window, 0, 0); math.Abs(got-want) > 1e-9 {
		t.Errorf("the optimum is %g, want %g", got, want)
	}
}

func TestOracleIsALowerBound(t *testing.T) {
	opt := options(t)
	opt.Keep = true
	const loss = .17
	each(12, func(name string, s *simulator.Session, p actr.Pool) {
		best := simulator.Optimum(s, p, true, loss, 200_000)
		if best != best {
			return
		}
		for _, sp := range algorithms.Specs(nil) {
			_, r := steps(s, p, sp, opt)
			if c := r.Cost + loss*float64(r.Forced+r.Unavoidable); c < best-1e-9*max(best, 1) {
				t.Errorf("%s %s: %g beats the optimum %g", name, sp.Name, c, best)
			}
		}
	})
}

// Sessions replayed at the same time do not affect each other.
func TestSessionsAreIsolated(t *testing.T) {
	opt := options(t)
	type run struct {
		s  simulator.Session
		p  actr.Pool
		sp algorithms.Spec
		r  simulator.Result
	}
	var runs []run
	each(2, func(name string, s *simulator.Session, p actr.Pool) {
		for _, sp := range algorithms.Specs(nil) {
			runs = append(runs, run{*s, p, sp, simulator.Run(s, p, start(sp), opt, nil)})
		}
	})
	var wg sync.WaitGroup
	for g := range 4 {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := g; i < len(runs); i += 4 {
				r := &runs[i]
				s := r.s
				if got := simulator.Run(&s, r.p, start(r.sp), opt, nil); got != r.r {
					t.Errorf("%s: a concurrent replay differs", r.sp.Name)
				}
			}
		}()
	}
	wg.Wait()
}

// Policies that hold no USD constant decide the same at eight times the prices.
func TestCostOnlyPoliciesIgnoreTheCurrency(t *testing.T) {
	opt := options(t)
	each(2, func(name string, s *simulator.Session, p actr.Pool) {
		scaled := p
		scaled.Models = append([]actr.Model(nil), p.Models...)
		for i := range scaled.Models {
			m := &scaled.Models[i]
			m.In, m.Read, m.Write, m.Out = 8*m.In, 8*m.Read, 8*m.Write, 8*m.Out
		}
		for _, n := range []string{"A-stateless", "B-widest", "C-recent", "D-minfit", "E-cost", "F-hysteresis", "G-rolling", "H-quantile"} {
			a, ra := steps(s, p, spec(t, n), opt)
			b, rb := steps(s, scaled, spec(t, n), opt)
			for i := range a {
				if a[i].Model != b[i].Model {
					t.Fatalf("%s %s: request %d moved", name, n, i)
				}
			}
			if math.Abs(rb.Cost-8*ra.Cost) > 1e-6*rb.Cost {
				t.Errorf("%s %s: cost did not scale", name, n)
			}
		}
	})
}

// A larger loss never buys more refusals from J, summed over sessions.
func TestMoreLossMoreProtection(t *testing.T) {
	opt := options(t)
	last := math.MaxInt
	for _, loss := range []float64{0, .1, 1, 10, 100} {
		sp, forced := spec(t, "J-utility+risk"), 0
		sp.Par.Loss = loss
		each(10, func(_ string, s *simulator.Session, p actr.Pool) {
			forced += simulator.Run(s, p, start(sp), opt, nil).Forced
		})
		if forced > last {
			t.Errorf("loss %g: %d refusals, more than %d at a smaller loss", loss, forced, last)
		}
		last = forced
	}
}

// A decision and a receipt allocate nothing, and state does not grow.
func TestDecisionsDoNotAllocate(t *testing.T) {
	p := simulator.Pools()["S-mono"]
	env := &actr.Env{Models: p.Models, Known: 15, Lock: true, Risk: risk(t)}
	env.Truth = func() (int, int) { return 100, 2 }
	for _, sp := range algorithms.Specs(nil) {
		pol := sp.New(env, sp.Par, 1)
		o := actr.Obs{Est: 50_000, Reserve: 8192, Held: 1, Feasible: 14}
		n := testing.AllocsPerRun(2000, func() {
			o.Now += 5
			o.Est = 20_000 + (o.Est+3001)%80_000
			pol.Served(&o, pol.Choose(&o), o.Est, 0, 500)
		})
		if n != 0 {
			t.Errorf("%s: %g allocations per decision", sp.Name, n)
		}
	}
}

func FuzzForecast(f *testing.F) {
	f.Add(1000, 5000, 60_000, uint8(3))
	f.Fuzz(func(t *testing.T, a, b, room int, n uint8) {
		r := risk(t)
		var l actr.Loops
		for i := range int(n) {
			l.See(&actr.Obs{Est: abs(a+i*b) % 2_000_000, Tool: i%3 != 0})
		}
		for _, p := range []float64{r.Curve(room), r.Session(&l, 8, room), r.Rich(&l, abs(a)%2_000_000, room)} {
			if !(p >= 0 && p <= 1) {
				t.Fatalf("chance %g", p)
			}
			if lo, hi := r.Interval(&l, p, 1); !(lo >= 0 && lo <= hi && hi <= 1) {
				t.Fatalf("interval %g %g", lo, hi)
			}
		}
		if wide := abs(room) % 1_000_000; r.Curve(wide) < r.Curve(wide+1000) || r.Rich(&l, 1000, wide) < r.Rich(&l, 1000, wide+1000)-1e-12 {
			t.Fatal("more room, more risk")
		}
	})
}

func abs(x int) int {
	if x < 0 {
		return max(-x, 0)
	}
	return x
}
