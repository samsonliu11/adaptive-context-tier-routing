// Copy this file into src/semantic-router/pkg/sessionpolicy of an upstream
// checkout and run it there: it writes random decisions with upstream's own
// utilities, quality left out, which sim/upstream_test.go replays.
package sessionpolicy

import (
	"encoding/json"
	"math/rand/v2"
	"os"
	"testing"
	"time"
)

func TestDumpUtilityCases(t *testing.T) {
	path := os.Getenv("ACTR_DUMP")
	if path == "" {
		t.Skip("ACTR_DUMP is not set")
	}
	r := rand.New(rand.NewPCG(17, 19))
	type out struct {
		Prices     [2][4]float64 // held, other: input, cache read, cache write, output, USD per million
		SameVendor bool
		Prefix     int
		Cov        [2]int
		Loops      []int
		Flap       bool
		Diff       float64 // U(other) - U(held)
	}
	params := DefaultParams()
	params.ValueUSD = 0
	now := time.Unix(1_800_000_000, 0)
	var cases []out
	for range 2000 {
		c := out{Prefix: 2000 + r.IntN(300_000), SameVendor: r.IntN(2) == 0, Flap: r.IntN(4) == 0}
		steps := [2]Step{{Model: "held", Vendor: "a"}, {Model: "other", Vendor: "b", Rung: 1}}
		if c.SameVendor {
			steps[1].Vendor = "a"
		}
		for i := range steps {
			in := .05 + 5*r.Float64()
			v := [4]float64{in, in * (.05 + .3*r.Float64()), in * (1 + .5*r.Float64()), in * (2 + 5*r.Float64())}
			c.Prices[i] = v
			steps[i].Prices = Prices{Input: v[0] / 1e6, CacheRead: v[1] / 1e6, CacheWrite: v[2] / 1e6, Output: v[3] / 1e6}
		}
		m := &Memory{}
		for range 1 + r.IntN(10) {
			n := 1 + r.IntN(20)
			c.Loops = append(c.Loops, n)
			m.Records = append(m.Records, Record{Model: "held", Requests: n})
		}
		if c.Flap {
			m.Records[len(m.Records)-1].Model = "other"
		}
		held := Warm{Model: "held", PrefixTokens: c.Prefix, ReadShare: 1, LastUsedAt: now.Unix() - 10}
		if c.Cov[0] = c.Prefix; r.IntN(3) == 0 {
			held.LastUsedAt -= 4000
			c.Cov[0] = 0
		}
		m.Warm = append(m.Warm, held)
		if r.IntN(2) == 0 {
			c.Cov[1] = r.IntN(c.Prefix)
			m.Warm = append(m.Warm, Warm{Model: "other", PrefixTokens: c.Cov[1], LastUsedAt: now.Unix() - 20})
		}
		got := m.Decide(Situation{At: now, Held: steps[0], TopRung: 1, Candidates: []Candidate{{ActionKeep, steps[0]}, {ActionModelUp, steps[1]}}}, params, DefaultPriors())
		c.Diff = got.Actions[ActionModelUp].U - got.Actions[ActionKeep].U
		cases = append(cases, c)
	}
	b, err := json.Marshal(cases)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, b, 0o644); err != nil {
		t.Fatal(err)
	}
}
