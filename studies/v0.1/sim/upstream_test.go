package main

import (
	"encoding/json"
	"math"
	"os"
	"testing"
)

// The cases come from upstream's own code; see tests/upstream.
func upstream(t *testing.T, name string, v any) {
	b, err := os.ReadFile("../tests/upstream/" + name)
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(b, v); err != nil {
		t.Fatal(err)
	}
}

func model(v [4]float64) Model {
	return Model{Window: m1, In: v[0], Read: v[1], Write: v[2], Out: v[3], TTL: 300, Priced: true}
}

func TestPaybackMatchesUpstream(t *testing.T) {
	var cases []struct {
		Cur, Prop     [4]float64
		In, Read, Out int
		Age           float64
		Hold          bool
		CostCur       float64
	}
	upstream(t, "cache_switch.json", &cases)
	holds := 0
	for i, c := range cases {
		e := &Env{Models: []Model{model(c.Cur), model(c.Prop)}, Known: 3}
		if got := e.Models[0].Cost(c.In, c.Read, c.Out); math.Abs(got-c.CostCur) > 1e-9 {
			t.Fatalf("case %d: cost %v, upstream %v", i, got, c.CostCur)
		}
		p := &payback{Env: e}
		o := Obs{Held: 0, Est: c.In, Feasible: 3}
		p.Served(&o, 0, c.In, c.Read, c.Out)
		o.Now = c.Age
		if p.blind(3, c.In) == 0 { // the base selection proposes no switch
			continue
		}
		if c.Hold {
			holds++
		}
		if got := p.Choose(&o) == 0; got != c.Hold {
			t.Fatalf("case %d: hold %v, upstream %v: %+v", i, got, c.Hold, c)
		}
	}
	if holds < 100 {
		t.Errorf("only %d cases hold", holds)
	}
}

func TestUtilityMatchesUpstream(t *testing.T) {
	var cases []struct {
		Prices     [2][4]float64
		SameVendor bool
		Prefix     int
		Cov        [2]int
		Loops      []int
		Flap       bool
		Diff       float64
	}
	upstream(t, "session_policy.json", &cases)
	for i, c := range cases {
		e := &Env{Models: []Model{model(c.Prices[0]), model(c.Prices[1])}, Known: 3, Lock: true}
		if !c.SameVendor {
			e.Models[1].Vendor = 1
		}
		p := newUtility(e, Params{}).(*utility)
		for _, n := range c.Loops {
			p.length[p.n%8] = int32(n)
			p.n++
		}
		if c.Flap {
			p.hist[3] = 1
		}
		o := Obs{Held: 0, Est: c.Prefix + newPerReq, Feasible: 3}
		o.Cov[0], o.Cov[1] = c.Cov[0], c.Cov[1]
		if got := p.price(&o, 0) - p.price(&o, 1); math.Abs(got-c.Diff) > 5e-6 { // upstream rounds to 1e-6
			t.Fatalf("case %d: %v, upstream %v: %+v", i, got, c.Diff, c)
		}
	}
}
