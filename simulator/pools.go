package simulator

import . "actr/src/actr"

const (
	k32  = 32_768
	k128 = 131_072
	k256 = 262_144
	m1   = 1_048_576
)

func synth(name string, w int, in float64, vendor int) Model {
	return Model{Name: name, Window: w, In: in, Read: 0.1 * in, Write: 1.25 * in, Out: 5 * in, TTL: 300, Priced: true, Vendor: vendor}
}

const (
	srcSynth = "synthetic, not a vendor price"
	srcReal  = "vendor list prices read 2026-12-25 and 26; see references/pricing.md and studies/v0.1/references/pricing.md"
)

// Pools returns the candidate sets by name. S- pools are made up, R- pools
// carry list prices. The first eight are v0.1's.
func Pools() map[string]Pool {
	haiku := Model{Name: "claude-haiku-4.5", Window: 200_000, In: 1, Read: .10, Write: 1.25, Out: 5, TTL: 300, Priced: true}
	sonnet := Model{Name: "claude-sonnet-5.6", Window: 1_000_000, In: 2, Read: .10, Write: 2.5, Out: 10, TTL: 300, Priced: true}
	// Claude 4.7 and later count about 30% more tokens for the same text than
	// Haiku 4.5, so a Haiku-counted token costs 1.3 of Sonnet's.
	sonnet30 := Model{Name: "claude-sonnet-5.6", Window: 769_231, In: 2.6, Read: .13, Write: 3.25, Out: 13, TTL: 300, Priced: true}
	// GPT-5.4 mini accepts 272K input tokens, not its 400K window; GPT-5.4 is
	// taken at its window less its 128K output limit. With the fixed 32K
	// reserve these windows admit exactly that much input.
	mini := Model{Name: "gpt-5.4-mini", Window: 272_000 + 32_000, In: .75, Read: .075, Write: .75, Out: 4.5, TTL: 1800, Priced: true, Vendor: 1}
	gpt := Model{Name: "gpt-5.4", Window: 922_000 + 32_000, In: 2.5, Read: .25, Write: 2.5, Out: 15, Thresh: 272_000, MulIn: 2, MulOut: 1.5, TTL: 1800, Priced: true, Vendor: 1}
	miniAsRead, gptAsRead := mini, gpt
	miniAsRead.Window, gptAsRead.Window = 400_000, 1_050_000
	same := func(name string, w, vendor int) Model { return synth(name, w, .80, vendor) }
	// A narrow model whose cache reads are nearly free and lives an hour.
	cached := synth("n128k", k128, .80, 1)
	cached.Read, cached.TTL = .008, 3600
	// Haiku 5.5 charges five times its prices above 100K prompt tokens and has
	// Sonnet's window and tokenizer, so a tier no longer trades price for room.
	haiku55 := Model{Name: "claude-haiku-5.5", Window: 1_000_000, In: .10, Read: .01, Write: .125, Out: .50, Thresh: 100_000, MulIn: 5, MulOut: 5, TTL: 300, Priced: true}
	list := []Pool{
		{Name: "S-mono", Provenance: srcSynth, Models: []Model{synth("n32k", k32, .10, 0), synth("n128k", k128, .30, 1), synth("w256k", k256, .80, 2), synth("w1m", m1, 2, 3)}},
		{Name: "S-steep", Provenance: srcSynth, Models: []Model{synth("n32k", k32, .10, 0), synth("n128k", k128, .30, 1), synth("w256k", k256, .80, 2), synth("w1m", m1, 8, 3)}},
		{Name: "S-widecheap", Provenance: srcSynth, Models: []Model{synth("n32k", k32, .50, 0), synth("n128k", k128, .80, 1), synth("w256k", k256, 1, 2), synth("w1m", m1, .15, 3)}},
		{Name: "R-anthropic", Provenance: srcReal, Models: []Model{haiku, sonnet}},
		{Name: "R-openai", Provenance: srcReal, Models: []Model{miniAsRead, gptAsRead}},
		{Name: "R-openai-maxin", Provenance: srcReal, Models: []Model{mini, gpt}},
		{Name: "R-anthropic-tok30", Provenance: srcReal, Models: []Model{haiku, sonnet30}},
		{Name: "R-mixed", Provenance: srcReal, Models: []Model{haiku,
			{Name: "deepseek-v4.1-flash", Window: 1_000_000, In: .15, Read: .003, Write: .15, Out: .60, TTL: 3600, Priced: true, Vendor: 2}}},
		{Name: "R-anthropic-now", Provenance: srcReal, Models: []Model{haiku55, sonnet}},
		{Name: "S-flat", Provenance: srcSynth, Models: []Model{same("n128k", k128, 1), same("w1m", m1, 3)}},
		{Name: "S-narrowcache", Provenance: srcSynth, Models: []Model{cached, synth("w1m", m1, .80, 3)}},
		{Name: "S-two", Provenance: srcSynth, Models: []Model{synth("n128k", k128, .30, 1), synth("w1m", m1, 2, 3)}},
	}
	out := map[string]Pool{}
	for _, p := range list {
		out[p.Name] = p
	}
	return out
}
