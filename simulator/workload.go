package simulator

import (
	"hash/fnv"
	"math"
	"math/rand/v2"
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
	Compact     bool    // the client had just compacted by itself
}

// Session is one agent session.
type Session struct {
	ID       string
	Deny     uint32 // candidates policy or capability excludes
	Unpriced uint32 // candidates with no configured price
	Lag      int    // usage receipts arrive this many requests late
	Reqs     []Request

	peak, ends []int
}

// loop is how far the rest of request i's tool loop grows the prompt, and how
// many requests it takes.
func (s *Session) loop(i int) (growth, requests int) {
	if s.peak == nil {
		s.peak, s.ends = make([]int, len(s.Reqs)), make([]int, len(s.Reqs))
		for k := len(s.Reqs) - 1; k >= 0; k-- {
			s.peak[k], s.ends[k] = max(s.peak[k], s.Reqs[k].In), max(s.ends[k], k)
			if q := s.Reqs[k]; q.Tool {
				s.peak[q.Parent], s.ends[q.Parent] = max(s.peak[q.Parent], s.peak[k]), max(s.ends[q.Parent], s.ends[k])
			}
		}
	}
	return s.peak[i] - s.Reqs[i].In, s.ends[i] - i + 1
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

// Scenarios are the workload families of the study, in the brief's order.
var Scenarios = []string{
	"01-monotone", "02-decreasing", "03-alternating", "04-sudden-large", "05-coding-agent",
	"06-long-tool-loops", "07-compaction", "08-resets", "09-concurrent-users", "10-failures",
	"11-missing-price", "12-cache-invalidation", "13-bad-estimates", "14-output-budgets", "15-expensive-wide",
	"16-wide-cheaper", "17-adversarial", "18-out-of-order", "19-memory-loss", "20-non-portable",
	"21-retrieval", "22-reasoning", "23-bursts", "24-marathon",
}

// ScenarioPool is the candidate pool a scenario runs on.
func ScenarioPool(name string) string {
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

// Generate builds synthetic session k of a scenario.
func Generate(name string, seed uint64, k int) Session {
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
	case "21-retrieval":
		// Each instruction brings its own documents and drops the last ones.
		for i, n := 0, g.between(8, 25); i < n; i++ {
			g.shrink(g.static + 700*i + g.between(4_000, 90_000))
			g.loop(g.turns(2.5), 1200, 1)
		}
	case "22-reasoning":
		// Few tools; the growth is the model's own text.
		for i, n := 0, g.between(8, 20); i < n; i++ {
			for j, m := 0, g.turns(4); j < m; j++ {
				g.call(g.between(50, 600), j > 0)
				q := &g.s.Reqs[g.last]
				q.Out = min(int(g.logn(3500, .8)), g.reserve)
				g.ctx = q.In + q.Out
			}
		}
	case "23-bursts":
		// Quiet loops, and now and then one that reads a great deal.
		for i, n := 0, g.between(12, 30); i < n; i++ {
			if g.r.Float64() < .12 {
				g.loop(g.between(8, 25), 9_000, .7)
			} else {
				g.loop(g.turns(4), 500, 1)
			}
			if g.ctx > limit {
				g.shrink(g.static + g.between(6_000, 20_000))
			}
		}
	case "24-marathon":
		g.agent(g.between(1, 3), 300, 900, 900_000, nil)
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
