package main

import (
	"fmt"
	"math"
	"math/rand/v2"
	"os"
	"slices"
	"strings"
	"testing"
)

var testPrior = Prior{Growth: []int{0, 500, 4000, 12_000, 30_000, 90_000}, Tail: []float64{.8, .7, .6, .5, .4, .2, .1, .01, 0, 0, 0}}

func near(a, b float64) bool { return math.Abs(a-b) <= 1e-9*max(1, math.Abs(a)) }

func objective(r Result) float64 {
	return r.Cost + compactionUSD*float64(r.Forced+r.Unavoidable)
}

func TestCost(t *testing.T) {
	p := pools()["R-openai"].Models[1] // 2.50 in, 0.25 cached, 15 out; x2 and x1.5 above 272K
	for _, c := range []struct {
		in, read, out int
		want          float64
	}{
		{100_000, 0, 1000, .25 + .015},
		{100_000, 90_000, 1000, .0225 + .025 + .015},
		{272_000, 272_000, 0, .068},
		{300_000, 200_000, 1000, 2*(.05+.25) + 1.5*.015},
		{10_000, 20_000, 0, .0025},
	} {
		if got := p.Cost(c.in, c.read, c.out); !near(got, c.want) {
			t.Errorf("Cost(%d, %d, %d) = %v, want %v", c.in, c.read, c.out, got, c.want)
		}
	}
	h := pools()["R-anthropic"].Models[0]
	if got, want := h.Rewrite(100_000, 40_000), 60_000*(1.25-.10)/1e6; !near(got, want) {
		t.Errorf("Rewrite = %v, want %v", got, want)
	}
}

// each calls f for a few sessions of every scenario under every policy.
func each(n int, f func(name string, s *Session, p Pool, sp Spec)) {
	for _, name := range scenarios {
		for k := range n {
			s := generate(name, 77, k)
			for _, sp := range specs(nil) {
				f(name, &s, pools()[scenarioPool(name)], sp)
			}
		}
	}
}

func TestHardConstraints(t *testing.T) {
	for _, lock := range []bool{true, false} {
		each(4, func(name string, s *Session, p Pool, sp Spec) {
			prev := make([]Step, len(s.Reqs))
			r := run(s, p, sp, testPrior, Options{Lock: lock}, func(i int, st Step) {
				prev[i] = st
				q := s.Reqs[i]
				if (s.Deny|q.Down)>>st.Model&1 == 1 {
					t.Fatalf("%s %s: request %d on an excluded model", name, sp.Name, i)
				}
				if q.Parent < 0 || !(q.Tool && lock || q.Bound) || st.Forced {
					return
				}
				held := prev[q.Parent].Model
				if (s.Deny|q.Down)>>held&1 == 0 && st.Model != held {
					t.Fatalf("%s %s: bound request %d moved from %d to %d", name, sp.Name, i, held, st.Model)
				}
			})
			if r.Violations != 0 {
				t.Errorf("%s %s: %d infeasible choices", name, sp.Name, r.Violations)
			}
			if r.Requests != len(s.Reqs) {
				t.Errorf("%s %s: %d of %d requests", name, sp.Name, r.Requests, len(s.Reqs))
			}
		})
	}
}

func TestDeterministicAndCausal(t *testing.T) {
	r := rand.New(rand.NewPCG(5, 5))
	each(2, func(name string, s *Session, p Pool, sp Spec) {
		record := func(s *Session) (out []Step) {
			out = make([]Step, len(s.Reqs))
			run(s, p, sp, testPrior, Options{Lock: true}, func(i int, st Step) { out[i] = st })
			return out
		}
		a := record(s)
		if !slices.Equal(a, record(s)) {
			t.Fatalf("%s %s: two runs differ", name, sp.Name)
		}
		cut := len(s.Reqs) / 2
		other := *s
		other.Reqs = slices.Clone(s.Reqs)
		for i := cut; i < len(other.Reqs); i++ {
			q := &other.Reqs[i]
			q.In, q.Out, q.T, q.Tool = 1000+r.IntN(400_000), r.IntN(900), q.T+500, r.IntN(2) == 0
			q.LCP = min(q.LCP, q.In)
		}
		if !slices.Equal(a[:cut], record(&other)[:cut]) {
			t.Fatalf("%s %s: an earlier decision depends on later requests", name, sp.Name)
		}
	})
}

func TestOracleBoundsEveryPolicy(t *testing.T) {
	for _, lock := range []bool{true, false} {
		opt := Options{Lock: lock, Keep: true}
		best := map[string]float64{}
		each(3, func(name string, s *Session, p Pool, sp Spec) {
			if name == "13-bad-estimates" { // a policy may there overflow a window the oracle must respect
				return
			}
			if _, ok := best[s.ID]; !ok {
				best[s.ID] = optimum(s, p, opt, 1<<20)
			}
			if r := run(s, p, sp, testPrior, opt, nil); !(objective(r) >= best[s.ID]-1e-9) {
				t.Errorf("%s %s: %v is below the oracle's %v", s.ID, sp.Name, objective(r), best[s.ID])
			}
		})
	}
}

// script plays a fixed list of choices.
type script struct {
	none
	pick []int
	n    int
	bad  bool
}

func (s *script) Choose(o *Obs) int {
	m := s.pick[s.n]
	s.n++
	if o.Feasible>>m&1 == 0 {
		s.bad = true
	}
	return m
}

func TestOracleMatchesExhaustiveSearch(t *testing.T) {
	r := rand.New(rand.NewPCG(1, 2))
	for trial := range 60 {
		p := pools()[[]string{"S-mono", "S-steep", "S-widecheap"}[trial%3]]
		opt := Options{Lock: trial%2 == 0, Keep: true}
		s := Session{ID: "tiny"}
		tm := 0.0
		for i := range 6 {
			q := Request{T: tm, Dur: 1, In: 5000 + r.IntN(200_000), Out: r.IntN(3000), Reserve: 4096, Est: 1, Parent: i - 1 - r.IntN(2), Tool: r.IntN(3) == 0}
			if q.Parent < 0 {
				q.Parent, q.Tool = -1, false
			} else {
				q.LCP = r.IntN(min(q.In, s.Reqs[q.Parent].In) + 1)
			}
			tm += float64(10 + r.IntN(400))
			s.Reqs = append(s.Reqs, q)
		}
		best := math.Inf(1)
		for code := range 4096 {
			pl := &script{pick: make([]int, 6)}
			for i := range pl.pick {
				pl.pick[i] = code >> (2 * i) & 3
			}
			sp := Spec{New: func(*Env, Params, uint64) Policy { return pl }}
			if res := run(&s, p, sp, Prior{}, opt, nil); !pl.bad {
				best = min(best, objective(res))
			}
		}
		if got := optimum(&s, p, opt, 1<<20); !near(got, best) {
			t.Fatalf("trial %d: oracle %v, exhaustive %v", trial, got, best)
		}
	}
}

// Where a model left behind loses its cache before the session returns, with
// the full round trip in the price of a move and no risk term, the release rule
// keeps the classic rent-or-buy guarantee: on the excess over an ideal whose
// caches are always warm, 1 + 1/lambda times the best, plus one request's
// excess for each narrow phase.
func TestReleaseIsRobust(t *testing.T) {
	p := pools()["R-anthropic"]
	for m := range p.Models {
		p.Models[m].TTL = 8 // requests come every 5 s
	}
	for _, lam := range []float64{.25, .5, 1} {
		t.Run(fmt.Sprint(lam), func(t *testing.T) {
			t.Parallel()
			r := rand.New(rand.NewPCG(4, 4))
			sp := Spec{Par: Params{Lambda: lam, Horizon: 200, Ret: 1}, New: func(e *Env, par Params, _ uint64) Policy { return &release{Env: e, Params: par} }}
			worst := 0.0
			for range 150 {
				var lens []int
				for range 1 + r.IntN(4) {
					lens = append(lens, 1+r.IntN(3), 1+int(math.Exp(6.2*r.Float64())))
				}
				lens = append(lens, 1)
				wide, low := 260_000, 140_000
				s := phases(wide, low, 5, lens)
				free := 0.0
				for _, q := range s.Reqs {
					m := &p.Models[0]
					if q.In == wide {
						m = &p.Models[1]
					}
					free += m.Cost(q.In, q.LCP, q.Out)
				}
				rate := p.Models[1].Cost(low, low, 500) - p.Models[0].Cost(low, low, 500)
				got := objective(run(&s, p, sp, Prior{}, Options{Keep: true}, nil)) - free
				best := optimum(&s, p, Options{Keep: true}, 1<<20) - free
				if best < -1e-9 {
					t.Fatalf("the ideal costs %v more than the optimum", -best)
				}
				if slack := float64(len(lens)/2) * rate; got > (1+1/lam)*best+slack+1e-9 {
					t.Fatalf("lens=%v: excess %v, optimum's %v", lens, got, best)
				}
				if best > 0 {
					worst = max(worst, got/best)
				}
			}
			t.Logf("worst excess ratio %.3f, bound %.3f", worst, 1+1/lam)
		})
	}
}

func TestMissingPrices(t *testing.T) {
	p := pools()["S-mono"]
	s := generate("05-coding-agent", 9, 0)
	s.Deny = 0
	for _, name := range []string{"U-payback", "V-utility", "W-utility+risk", "H-voc", "I-release"} {
		sp := specs(nil)[slices.IndexFunc(specs(nil), func(s Spec) bool { return s.Name == name })]
		e := &Env{Models: p.Models, Known: 0b0111, Lock: true, Prior: testPrior}
		o := Obs{Est: 50_000, Reserve: 8192, Held: 3, Feasible: 0b1110}
		if m := sp.New(e, sp.Par, 1).Choose(&o); m != 3 {
			t.Errorf("%s leaves a held model without a price for %d", name, m)
		}
	}
	for _, sp := range specs(nil) { // no price at all must still route
		s.Unpriced = 0b1111
		if r := run(&s, p, sp, testPrior, Options{Lock: true}, nil); r.Violations+r.Failed != 0 {
			t.Errorf("%s without prices: %+v", sp.Name, r)
		}
	}
}

func TestReleaseBehaviour(t *testing.T) {
	p := pools()["S-mono"]
	e := &Env{Models: p.Models, Known: 0b1111, Lock: true, Prior: testPrior}
	par := Params{Lambda: .5, Loss: .5, Weight: 8, Horizon: 200}
	fresh := func() *release { return &release{Env: e, Params: par} }
	tight := Obs{Est: 118_000, Reserve: 8192, Held: 1, Feasible: 0b1110}
	tight.Cov[1] = 118_000
	if m := fresh().Choose(&tight); m < 2 {
		t.Error("stays where the next loop will likely overflow")
	}
	warm := Obs{Est: 40_000, Reserve: 8192, Held: 3, Feasible: 0b1110}
	warm.Cov[3] = 40_000
	if m := fresh().Choose(&warm); m != 3 {
		t.Error("leaves a warm cache before it has paid any excess")
	}
	cold := warm
	cold.Cov[3] = 0
	if m := fresh().Choose(&cold); m == 3 {
		t.Error("keeps the wide tier although its cache is gone")
	}
	pol := fresh()
	for range 40 {
		pol.Served(&warm, 3, 40_000, 39_000, 500)
	}
	if m := pol.Choose(&warm); m == 3 {
		t.Error("never releases a tier the session has outlived")
	}
}

func TestCompactionReturnsToRouter(t *testing.T) {
	p := pools()["S-mono"]
	s := Session{ID: "x", Reqs: []Request{
		{T: 0, In: 20_000, Out: 100, Reserve: 8192, Est: 1, Parent: -1},
		{T: 5, In: 30_000, Out: 100, Reserve: 8192, Est: 1, Parent: 0, LCP: 20_000, Tool: true},
		{T: 9, In: 30_500, Out: 100, Reserve: 8192, Est: 1, Parent: 1, LCP: 30_000, Tool: true},
	}}
	var steps []Step
	r := run(&s, p, specs(nil)[0], testPrior, Options{Lock: true}, func(_ int, st Step) { steps = append(steps, st) })
	if r.Forced != 1 || r.Failed != 0 {
		t.Fatalf("%+v", r)
	}
	if steps[1].Model != 1 || steps[1].In != 28_000 || steps[2].Model != 1 || steps[2].In != 28_500 {
		t.Errorf("%+v", steps)
	}
	if free := run(&s, p, specs(nil)[0], testPrior, Options{}, nil); free.Forced != 0 {
		t.Errorf("without a lock the router escalates instead: %+v", free)
	}
}

func TestSplitsAreDisjoint(t *testing.T) {
	d := data{set: "synth", split: "dev", seeds: 3, sessions: 1}
	seen := map[string]bool{}
	for _, it := range d.load() {
		seen[it.s.ID] = true
	}
	d.split = "eval"
	for _, it := range d.load() {
		if seen[it.s.ID] {
			t.Fatal(it.s.ID)
		}
	}
	const path = "../data/trace_features.csv.gz"
	if _, err := os.Stat(path); err != nil {
		t.Skip("no trace features")
	}
	n, sessions := 0, map[string]bool{}
	for _, s := range loadTrace(path, 32_000, 10) {
		id, _, _ := strings.Cut(s.ID, "/")
		sessions[id] = true
		n += len(s.Reqs)
		for i, q := range s.Reqs {
			if q.Parent >= i || q.LCP > q.In || q.Parent < 0 && q.Tool || i > 0 && q.T < s.Reqs[i-1].T {
				t.Fatalf("%s request %d: %+v", s.ID, i, q)
			}
		}
	}
	if n != 93_994 || len(sessions) != 336 {
		t.Errorf("%d requests in %d sessions", n, len(sessions))
	}
}
