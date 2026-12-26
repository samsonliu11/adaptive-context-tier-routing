package algorithms

import (
	"encoding/json"
	"math"
	"math/rand/v2"
	"os"
	"testing"

	"actr/src/actr"
)

// parityCase is one priced decision: what O-netloss charges each candidate for
// the chance that the coming loop outgrows it. The router branch carries the
// same file and has to reach the same numbers.
type parityCase struct {
	Tokens, Reserve int
	Loss            float64
	Windows         []int
	Prices          [][3]float64 // cache read, cache write, output, USD per million tokens
	Chance, Price   []float64
}

// parityData is the file: the growth curve, at 512·2^(i/2) tokens, and cases.
type parityData struct {
	Tail  []float64
	Cases []parityCase
}

const parityFile = "../tests/testdata/router_parity.json"

func TestRouterParityFile(t *testing.T) {
	var risk actr.Risk
	raw, err := os.ReadFile("../data/risk_curve.json")
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(raw, &risk); err != nil {
		t.Fatal(err)
	}
	r := rand.New(rand.NewPCG(7, 7))
	windows := []int{65_536, 131_072, 200_000, 262_144, 400_000, 1_000_000}
	var cases []parityCase
	for len(cases) < 60 {
		c := parityCase{Tokens: r.IntN(300_000), Reserve: []int{0, 8_192, 32_000, 64_000}[r.IntN(4)], Loss: []float64{.17, .5, 2, 10}[r.IntN(4)]}
		env := &actr.Env{Lock: true, Risk: &risk}
		for m := range 2 + r.IntN(3) {
			read, out := .1*float64(1+r.IntN(10)), 5*float64(1+r.IntN(5))
			c.Windows = append(c.Windows, windows[r.IntN(len(windows))])
			c.Prices = append(c.Prices, [3]float64{read, 12.5 * read, out})
			env.Models = append(env.Models, actr.Model{Window: c.Windows[m], In: 10 * read, Read: read, Write: 12.5 * read, Out: out, Priced: true})
			env.Known |= 1 << m
		}
		p := NewUtility(env, Params{Loss: c.Loss, Forecast: "curve", Net: true, After: 70})
		o := &actr.Obs{Est: c.Tokens, Reserve: c.Reserve}
		for m := range env.Models {
			chance := p.chance(o, m)
			c.Chance = append(c.Chance, chance)
			c.Price = append(c.Price, chance*p.loss(o, m))
		}
		cases = append(cases, c)
	}
	if os.Getenv("UPDATE_PARITY") != "" {
		raw, _ := json.Marshal(parityData{risk.Tail, cases})
		if err := os.WriteFile(parityFile, append(raw, '\n'), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	raw, err = os.ReadFile(parityFile)
	if err != nil {
		t.Fatal(err)
	}
	var file parityData
	if err := json.Unmarshal(raw, &file); err != nil || len(file.Cases) != len(cases) {
		t.Fatal(err, len(file.Cases))
	}
	stored := file.Cases
	for i, c := range cases {
		for m := range c.Price {
			if math.Abs(c.Price[m]-stored[i].Price[m]) > 1e-12 || math.Abs(c.Chance[m]-stored[i].Chance[m]) > 1e-12 {
				t.Fatalf("case %d candidate %d moved: %v, stored %v", i, m, c, stored[i])
			}
		}
	}
}
