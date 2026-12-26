package simulator

import (
	"math"

	. "actr/src/actr"
)

// The oracle knows the whole session. It finds, exactly, the cheapest
// assignment under the same locks, windows and caches, charging loss for
// a run of bound requests its model cannot hold and leaving the history as it was. It
// lower-bounds every policy run with Options.Keep, and no other run.
type oracle struct {
	s     *Session
	mod   []Model
	kids  [][]int32
	memo  map[okey]float64
	lock  bool
	limit int
	loss  float64
}

type okey struct {
	node int32
	held int8
	over bool
	anc  [4]int32
}

type ostate struct {
	anc  [4]int32
	cov  [4]int
	over bool // the parent's refusal is already charged
}

func (r *oracle) value(i, held int, st ostate) float64 {
	q := &r.s.Reqs[i]
	for m := range r.mod {
		c := min(st.cov[m], q.LCP)
		if held < 0 || c == 0 || st.anc[m] < 0 || q.T-r.s.Reqs[st.anc[m]].T >= r.mod[m].TTL {
			c, st.anc[m] = 0, -1
		}
		st.cov[m] = c
	}
	key := okey{int32(i), int8(held), st.over, st.anc}
	if v, ok := r.memo[key]; ok {
		return v
	}
	if len(r.memo) > r.limit {
		return math.NaN()
	}
	allowed := ^(r.s.Deny | q.Down) & (1<<len(r.mod) - 1)
	fit := Holding(r.mod, allowed, q.In+q.Reserve)
	// A router that underestimates the prompt may open on a model that then
	// refuses it, so the oracle may too.
	open := fit | Holding(r.mod, allowed, max(int(float64(q.In)*q.Est), 1)+q.Reserve)
	charged := st.over
	st.over = false
	locked := held >= 0 && allowed>>held&1 == 1 && (q.Tool && r.lock || q.Bound)
	best := math.Inf(1)
	for m := range r.mod {
		if allowed>>m&1 == 0 || locked && m != held || !locked && open != 0 && open>>m&1 == 0 {
			continue
		}
		in, pen := q.In, 0.0
		if fit>>m&1 == 0 {
			in, pen = min(q.In, r.mod[m].Window), r.loss
			if locked && charged {
				pen = 0
			}
		}
		c := pen + r.mod[m].Cost(in, min(st.cov[m], in), min(q.Out, q.Reserve))
		next := st
		next.anc[m], next.cov[m], next.over = int32(i), q.In, fit>>m&1 == 0
		for _, k := range r.kids[i] {
			c += r.value(int(k), m, next)
		}
		if c < best || c != c {
			best = c
		}
	}
	if math.IsInf(best, 1) { // every candidate is down: the request fails
		best = 0
		for _, k := range r.kids[i] {
			best += r.value(int(k), max(held, 0), st)
		}
	}
	r.memo[key] = best
	return best
}

// Optimum returns the oracle's objective, or NaN when the state space passes
// limit.
func Optimum(s *Session, pool Pool, lock bool, loss float64, limit int) float64 {
	r := &oracle{s: s, mod: pool.Models, kids: make([][]int32, len(s.Reqs)), memo: map[okey]float64{}, lock: lock, limit: limit, loss: loss}
	for i, q := range s.Reqs {
		if q.Parent >= 0 {
			r.kids[q.Parent] = append(r.kids[q.Parent], int32(i))
		}
	}
	total := 0.0
	for i, q := range s.Reqs {
		if q.Parent < 0 {
			total += r.value(i, -1, ostate{anc: [4]int32{-1, -1, -1, -1}})
		}
	}
	return total
}
