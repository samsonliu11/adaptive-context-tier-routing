// Package actr holds what a context-tier policy may see and compute: prices,
// the request view, bounded session statistics and the overflow forecast.
package actr

import (
	"math"
	"slices"
)

const MaxModels = 32

// Constants of upstream's session policy (pkg/sessionpolicy/policy.go, main
// 56168028e): new and output tokens per request, prefill rate, USD per second,
// and the prior loop length with the loops it counts for.
const (
	NewPerReq     = 1500
	OutPerReq     = 600
	PrefillPerSec = 20_000
	USDPerSec     = 0.002
	LoopPrior     = 5
	LoopWeight    = 4
)

// Model is one routable candidate. Prices are USD per million tokens.
type Model struct {
	Name                 string
	Window               int
	In, Read, Write, Out float64
	Thresh               int // long-context threshold on the whole prompt; 0 = none
	MulIn, MulOut        float64
	TTL                  float64 // seconds a prompt cache survives without use
	Priced               bool
	Vendor               int
}

// Pool is a candidate set with the provenance of its prices.
type Pool struct {
	Name, Provenance string
	Models           []Model
}

func (m *Model) multipliers(in int) (float64, float64) {
	if m.Thresh > 0 && in > m.Thresh {
		return m.MulIn, m.MulOut
	}
	return 1, 1
}

// Cost prices a request whose uncached prompt is written to the cache. The
// long-context multiplier applies to every token of a request above Thresh.
func (m *Model) Cost(in, read, out int) float64 {
	read = min(read, in)
	mi, mo := m.multipliers(in)
	return (mi*(float64(read)*m.Read+float64(in-read)*m.Write) + mo*float64(out)*m.Out) / 1e6
}

// Rewrite is the extra cost of writing uncached prompt tokens rather than
// reading them.
func (m *Model) Rewrite(in, cov int) float64 {
	return m.Cost(in, min(cov, in), 0) - m.Cost(in, in, 0)
}

// List is the cache-blind list price of a request, as a cost selector sees it.
func (m *Model) List(in, out int) float64 {
	mi, mo := m.multipliers(in)
	return (mi*float64(in)*m.In + mo*float64(out)*m.Out) / 1e6
}

// Warm is the steady cost of one more request of size in on a warm cache.
func (m *Model) Warm(in int) float64 { return m.Cost(in, max(in-NewPerReq, 0), OutPerReq) }

// Env is what a policy may know that does not change within a session.
type Env struct {
	Models []Model
	Known  uint32 // candidates with a configured price
	Lock   bool   // tool loops stay on the model that started them
	Risk   *Risk
	Truth  func() (growth, requests int) // the coming loop; set only for perfect-foresight bounds
}

// Obs is everything a policy sees of one request. It has no field for the
// request's true size, its output or anything later.
type Obs struct {
	Now          float64
	Est, Reserve int
	Tool         bool
	Held         int    // model serving this conversation, -1 for none
	Feasible     uint32 // candidates that pass every hard constraint
	Cov          [MaxModels]int
	Aux          bool // client housekeeping or compaction, outside the conversation's turns
	Expired      bool // the session was idle past the router memory's lifetime
}

// Policy decides one session's requests. Choose is not asked about a request
// that a lock binds; Served reports every completed one.
type Policy interface {
	Choose(o *Obs) int
	Served(o *Obs, m, in, read, out int)
}

func Has(mask uint32, m int) bool { return m >= 0 && mask>>m&1 == 1 }

// Blind is the cheapest candidate of mask by list price, ignoring caches. A
// candidate without a price ranks at the median of the priced ones.
func (e *Env) Blind(mask uint32, in int) int {
	var known [MaxModels]float64
	n := 0
	for m := range e.Models {
		if Has(e.Known, m) {
			known[n] = e.Models[m].List(in, OutPerReq)
			n++
		}
	}
	median := 0.0
	if n > 0 {
		slices.Sort(known[:n])
		median = known[n/2]
	}
	best, cost := -1, math.Inf(1)
	for m := range e.Models {
		if !Has(mask, m) {
			continue
		}
		c := median
		if Has(e.Known, m) {
			c = e.Models[m].List(in, OutPerReq)
		}
		if c < cost || c == cost && e.Models[m].Window < e.Models[best].Window {
			best, cost = m, c
		}
	}
	return best
}

// Holding keeps the candidates of mask whose window holds tokens.
func Holding(models []Model, mask uint32, tokens int) uint32 {
	for m := range models {
		if tokens > models[m].Window {
			mask &^= 1 << m
		}
	}
	return mask
}

func (e *Env) Widest(mask uint32) int {
	best := -1
	for m := range e.Models {
		if Has(mask, m) && (best < 0 || e.Models[m].Window > e.Models[best].Window) {
			best = m
		}
	}
	return best
}
