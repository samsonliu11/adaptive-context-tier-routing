// Package simulator replays agent sessions under a routing policy with tool
// loop locks, prompt caches, lost router memory, failures and compaction.
package simulator

import . "actr/src/actr"

// Client describes what the agent does when the router's model cannot hold its
// request: it sends the history to be summarized and goes on from the summary.
type Client struct {
	Static     int `json:"static"`      // system prompt and tools a compaction keeps
	Summary    int `json:"summary"`     // what replaces the history
	SummaryOut int `json:"summary_out"` // tokens written to make it
}

// V01 holds the values v0.1 assumed.
var V01 = Client{20_000, 8_000, 4_000}

const (
	memoryTTL = 24 * 3600.0 // router session memory
	auxLen    = 5_000       // a parentless call below this is client housekeeping
)

// Result totals one session under one policy.
type Result struct {
	Requests, Decisions, Failed       int
	Forced, Unavoidable, Truncated    int
	Switches, Oscillations            int
	Promotions, Demotions, Violations int
	Forecasts, Asked                  int // forecasts computed, and decisions that could use one
	Sessions, Completed               int
	TokensIn, TokensRead, TokensOut   int
	Cost                              float64 // everything the candidates would bill, summaries included
	Summary                           float64 // the part spent on summaries after a refusal
	Invalidation                      float64 // the part spent rewriting prefixes after a switch
	Latency                           float64 // modelled seconds
}

// Step is one served request, for timelines.
type Step struct {
	Model, In, Demand int
	Cost              float64
	Forced            bool
}

type warmth struct {
	cov  int
	last float64
}

type node struct {
	model, prev int
	since       int // requests since the conversation last switched
	lost        int // tokens forced compactions took from the history
	in          int
	over        bool // Keep: already charged for the refusal
	warm        [MaxModels]warmth
}

type receipt struct {
	due          int
	o            Obs
	m, in, r, ou int
}

// Options are the regime and the evidence a run gives its policies.
type Options struct {
	Lock     bool // tool loops are bound to their model
	ExactCov bool // the router knows how much prompt each cache really holds
	// Keep counts a refusal once per bound run of requests and leaves the
	// history as it was. The oracle assumes the same, so in this mode no policy
	// can beat it.
	Keep   bool
	Client Client
	Risk   *Risk
}

// Run replays a session under one policy. The policy sees only Obs.
func Run(s *Session, pool Pool, start func(*Env, uint64) Policy, opt Options, trace func(int, Step)) Result {
	models := pool.Models
	env := &Env{Models: models, Lock: opt.Lock, Risk: opt.Risk}
	at := 0
	env.Truth = func(room int) bool { return s.peak(at)-s.Reqs[at].In > room }
	for m := range models {
		if models[m].Priced && s.Unpriced>>m&1 == 0 {
			env.Known |= 1 << m
		}
	}
	var res Result
	nodes := make([]node, len(s.Reqs))
	pol := start(env, uint64(len(s.Reqs)))
	var mem [MaxModels]warmth // the router's own warm-cache records
	first, lastIn, lastAt := 0, 0, 0.0
	var late []receipt
	var o Obs
	for i := range s.Reqs {
		q := &s.Reqs[i]
		at = i
		for len(late) > 0 && late[0].due <= i {
			l := &late[0]
			pol.Served(&l.o, l.m, l.in, l.r, l.ou)
			mem[l.m] = warmth{l.in, l.o.Now}
			late = late[1:]
		}
		if q.Evict {
			res.count(pol)
			pol, late = start(env, uint64(i)), late[:0]
			mem, first, lastIn, lastAt = [MaxModels]warmth{}, 0, 0, 0
		}
		n := &nodes[i]
		n.prev, n.in = -1, q.In
		lcp, held := 0, -1
		if q.Parent >= 0 {
			p := &nodes[q.Parent]
			held, lcp = p.model, q.LCP
			if q.LCP*2 >= s.Reqs[q.Parent].In {
				n.lost = min(p.lost, q.In-1000)
			}
			n.lost = max(n.lost, 0)
			n.in, lcp = q.In-n.lost, max(0, min(q.LCP-n.lost, p.in))
			for m := range models {
				if w := p.warm[m]; w.cov > 0 && q.T-w.last < models[m].TTL {
					n.warm[m] = warmth{min(w.cov, lcp), w.last}
				}
			}
		}
		est := max(int(float64(n.in)*q.Est), 1)
		o = Obs{Now: q.T, Est: est, Reserve: q.Reserve, Tool: q.Tool, Held: held, Aux: q.Parent < 0 && i > 0 && est < auxLen, Expired: lastAt > 0 && q.T-lastAt > memoryTTL}
		var up uint32
		for m := range models {
			if s.Deny>>m&1 == 1 || q.Down>>m&1 == 1 {
				continue
			}
			up |= 1 << m
			switch w := mem[m]; {
			case opt.ExactCov:
				o.Cov[m] = n.warm[m].cov
			case held >= 0 && w.cov > 0 && q.T-w.last < models[m].TTL:
				o.Cov[m] = min(est, w.cov)
				if est*2 < lastIn { // a rewritten history keeps its first tokens at most
					o.Cov[m] = min(o.Cov[m], first)
				}
			}
		}
		o.Feasible = Holding(models, up, est+q.Reserve)
		fits := Holding(models, up, n.in+q.Reserve)
		res.Requests++
		if up == 0 {
			res.Failed++
			n.model, n.prev = held, held
			if q.Parent >= 0 {
				n.since = nodes[q.Parent].since + 1
			} else {
				n.model = 0
			}
			continue
		}
		var m int
		compact := false
		locked := held >= 0 && up>>held&1 == 1 && (q.Tool && opt.Lock || q.Bound)
		switch {
		case locked:
			m = held
			compact = fits>>m&1 == 0
		case o.Feasible == 0:
			m = env.Widest(up)
			compact = n.in+min(q.Out, 1024) > models[m].Window || opt.Keep && fits>>m&1 == 0
		default:
			m = choose(pol, &o, env, &res)
			compact = fits>>m&1 == 0
		}
		cost := 0.0
		if opt.Keep {
			n.over = compact
			if compact && locked && nodes[q.Parent].over {
				compact = false
			}
		}
		if compact && fits != 0 {
			res.Forced++
		} else if compact {
			res.Unavoidable++
		}
		if compact && !opt.Keep {
			// The client sends its history to be summarized, then goes on from
			// the summary. Both are new turns, so no lock binds them.
			c := o
			c.Tool, c.Aux, c.Reserve = false, true, opt.Client.SummaryOut
			c.Feasible = Holding(models, up, est+c.Reserve)
			sum := env.Widest(up)
			if c.Feasible != 0 {
				sum = choose(pol, &c, env, &res)
			}
			in := min(n.in, models[sum].Window-opt.Client.SummaryOut)
			read := min(n.warm[sum].cov, in)
			cost = models[sum].Cost(in, read, opt.Client.SummaryOut)
			res.Summary += cost
			res.TokensIn += in
			res.TokensRead += read
			res.TokensOut += opt.Client.SummaryOut
			res.Latency += float64(in-read)/PrefillPerSec + float64(opt.Client.SummaryOut)/60
			pol.Served(&c, sum, in, read, opt.Client.SummaryOut)

			small := min(n.in, opt.Client.Static+opt.Client.Summary)
			n.lost += n.in - small
			n.in = small
			n.warm[sum] = warmth{in, q.T}
			for k := range models {
				n.warm[k].cov = min(n.warm[k].cov, opt.Client.Static)
				o.Cov[k] = min(o.Cov[k], first)
			}
			lcp = min(lcp, opt.Client.Static)
			o.Tool, o.Est = false, max(int(float64(n.in)*q.Est), 1)
			o.Feasible = Holding(models, up, o.Est+o.Reserve)
			m = env.Widest(up)
			if o.Feasible != 0 {
				m = choose(pol, &o, env, &res)
			}
			if n.in+min(q.Out, 1024) > models[m].Window {
				res.Failed++
				m = env.Widest(up)
			}
		}
		out := min(q.Out, q.Reserve)
		sent := n.in
		if opt.Keep {
			sent = min(sent, models[m].Window)
		} else if room := models[m].Window - n.in; out > room {
			out = max(room, 0)
			if fits != 0 {
				res.Truncated++
			}
		}
		read := min(n.warm[m].cov, sent)
		cost += models[m].Cost(sent, read, out)
		res.Cost += cost
		res.TokensIn += sent
		res.TokensRead += read
		res.TokensOut += out
		res.Latency += .5 + float64(n.in-read)/PrefillPerSec + float64(out)/60
		n.model = m
		if held >= 0 {
			p := &nodes[q.Parent]
			n.prev, n.since = p.prev, p.since+1
			if m != held {
				res.Switches++
				if m == p.prev && p.since <= 10 {
					res.Oscillations++
				}
				if models[m].Window > models[held].Window {
					res.Promotions++
				} else {
					res.Demotions++
				}
				res.Invalidation += max(0, models[m].Cost(n.in, read, 0)-models[m].Cost(n.in, min(lcp, n.in), 0))
				n.prev, n.since = held, 0
			}
		}
		n.warm[m] = warmth{n.in, q.T}
		if trace != nil {
			trace(i, Step{m, n.in, n.in + q.Reserve, cost, compact})
		}
		lastAt = q.T
		if o.Aux {
			pol.Served(&o, m, n.in, read, out)
			continue
		}
		if first == 0 || est < first {
			first = min(est, opt.Client.Static)
		}
		lastIn = o.Est
		if s.Lag > 0 {
			late = append(late, receipt{i + 1 + s.Lag, o, m, n.in, read, out})
		} else {
			pol.Served(&o, m, n.in, read, out)
			mem[m] = warmth{n.in, q.T}
		}
	}
	res.count(pol)
	return res
}

// choose asks the policy and counts any answer outside the hard constraints.
func choose(p Policy, o *Obs, env *Env, res *Result) int {
	res.Decisions++
	m := p.Choose(o)
	if m < 0 || o.Feasible>>m&1 == 0 {
		res.Violations++
		return env.Widest(o.Feasible)
	}
	return m
}

func (r *Result) count(p Policy) {
	if c, ok := p.(interface{ Counts() (int, int) }); ok {
		f, a := c.Counts()
		r.Forecasts += f
		r.Asked += a
	}
}
