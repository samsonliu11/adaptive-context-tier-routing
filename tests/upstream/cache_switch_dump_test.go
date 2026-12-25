// Copy this file into src/semantic-router/pkg/selection of an upstream
// checkout and run it there: it writes random cache-switch cases with
// upstream's own verdicts, which sim/upstream_test.go replays.
package selection

import (
	"encoding/json"
	"math/rand/v2"
	"os"
	"testing"
	"time"

	"github.com/vllm-project/semantic-router/src/semantic-router/pkg/config"
	"github.com/vllm-project/semantic-router/src/semantic-router/pkg/modelpricing"
)

func TestDumpCacheSwitchCases(t *testing.T) {
	path := os.Getenv("ACTR_DUMP")
	if path == "" {
		t.Skip("ACTR_DUMP is not set")
	}
	r := rand.New(rand.NewPCG(11, 13))
	type out struct {
		Cur, Prop     [4]float64 // input, cache read, cache write, output
		In, Read, Out int
		Age           float64
		Hold          bool
		CostCur       float64
	}
	var cases []out
	for range 2000 {
		rate := func() ([4]float64, modelpricing.Rates) {
			in := .05 + 5*r.Float64()
			v := [4]float64{in, in * (.05 + .3*r.Float64()), in * (1 + .5*r.Float64()), in * (2 + 5*r.Float64())}
			return v, modelpricing.Rates{Currency: "USD", PromptPer1M: v[0], CachedInputPer1M: v[1], CacheWritePer1M: &v[2], CompletionPer1M: v[3]}
		}
		c := out{In: 1000 + r.IntN(300_000), Out: r.IntN(5000), Age: 400 * r.Float64()}
		c.Read = r.IntN(c.In)
		cv, cr := rate()
		pv, pr := rate()
		c.Cur, c.Prop = cv, pv
		usage := modelpricing.Usage{PromptTokens: c.In, CachedInputTokens: c.Read, CacheWriteTokens: c.In - c.Read, CompletionTokens: c.Out}
		got := EvaluateCacheSwitch(CacheSwitchInput{
			Current: "a", Proposed: "b", Rates: map[string]modelpricing.Rates{"a": cr, "b": pr},
			Receipt:    &modelpricing.Receipt{Model: "a", Usage: usage, CacheReported: true},
			ReceiptAge: time.Duration(c.Age * float64(time.Second)),
			Config:     config.CacheEconomicsConfig{CacheTTLSeconds: 300, DefaultRemainingTurns: 3},
		})
		if got.Decision == CacheEconomicsFallback {
			t.Fatalf("%+v", got)
		}
		c.Hold, c.CostCur = got.Decision == CacheEconomicsHold, got.CurrentTurnCost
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
