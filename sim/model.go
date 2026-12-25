package main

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

// Cost prices a request whose uncached prompt is written to the cache. The
// long-context multiplier applies to every token of a request above Thresh.
func (m *Model) Cost(in, read, out int) float64 {
	if read > in {
		read = in
	}
	mi, mo := 1.0, 1.0
	if m.Thresh > 0 && in > m.Thresh {
		mi, mo = m.MulIn, m.MulOut
	}
	return (mi*(float64(read)*m.Read+float64(in-read)*m.Write) + mo*float64(out)*m.Out) / 1e6
}

// Rewrite is the extra cost of writing uncached prompt tokens rather than
// reading them.
func (m *Model) Rewrite(in, cov int) float64 {
	if cov > in {
		cov = in
	}
	return m.Cost(in, cov, 0) - m.Cost(in, in, 0)
}

// List is the cache-blind list price of a request, as a cost selector sees it.
func (m *Model) List(in, out int) float64 {
	mi, mo := 1.0, 1.0
	if m.Thresh > 0 && in > m.Thresh {
		mi, mo = m.MulIn, m.MulOut
	}
	return (mi*float64(in)*m.In + mo*float64(out)*m.Out) / 1e6
}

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
	srcReal  = "vendor list prices read 2026-12-25; see references/pricing.md"
)

func pools() map[string]Pool {
	haiku := Model{Name: "claude-haiku-4.5", Window: 200_000, In: 1, Read: .10, Write: 1.25, Out: 5, TTL: 300, Priced: true}
	sonnet := Model{Name: "claude-sonnet-5.6", Window: 1_000_000, In: 2, Read: .10, Write: 2.5, Out: 10, TTL: 300, Priced: true}
	list := []Pool{
		{"S-mono", srcSynth, []Model{synth("n32k", k32, .10, 0), synth("n128k", k128, .30, 1), synth("w256k", k256, .80, 2), synth("w1m", m1, 2, 3)}},
		{"S-steep", srcSynth, []Model{synth("n32k", k32, .10, 0), synth("n128k", k128, .30, 1), synth("w256k", k256, .80, 2), synth("w1m", m1, 8, 3)}},
		{"S-widecheap", srcSynth, []Model{synth("n32k", k32, .50, 0), synth("n128k", k128, .80, 1), synth("w256k", k256, 1, 2), synth("w1m", m1, .15, 3)}},
		{"R-anthropic", srcReal, []Model{haiku, sonnet}},
		{"R-openai", srcReal, []Model{
			{Name: "gpt-5.4-mini", Window: 400_000, In: .75, Read: .075, Write: .75, Out: 4.5, TTL: 1800, Priced: true, Vendor: 1},
			{Name: "gpt-5.4", Window: 1_050_000, In: 2.5, Read: .25, Write: 2.5, Out: 15, Thresh: 272_000, MulIn: 2, MulOut: 1.5, TTL: 1800, Priced: true, Vendor: 1}}},
		// Two corrections found after the freeze. GPT-5.4 mini accepts 272K input
		// tokens, not its 400K window; GPT-5.4 is taken at its window less its
		// 128K output limit. With the trace's fixed 32K reserve these windows
		// admit exactly that much input.
		{"R-openai-maxin", srcReal, []Model{
			{Name: "gpt-5.4-mini", Window: 272_000 + 32_000, In: .75, Read: .075, Write: .75, Out: 4.5, TTL: 1800, Priced: true, Vendor: 1},
			{Name: "gpt-5.4", Window: 922_000 + 32_000, In: 2.5, Read: .25, Write: 2.5, Out: 15, Thresh: 272_000, MulIn: 2, MulOut: 1.5, TTL: 1800, Priced: true, Vendor: 1}}},
		// Claude 4.7 and later count about 30% more tokens for the same text than
		// Haiku 4.5, so a Haiku-counted token costs 1.3 of Sonnet's.
		{"R-anthropic-tok30", srcReal, []Model{haiku,
			{Name: "claude-sonnet-5.6", Window: 769_231, In: 2.6, Read: .13, Write: 3.25, Out: 13, TTL: 300, Priced: true}}},
		{"R-mixed", srcReal, []Model{haiku,
			{Name: "deepseek-v4.1-flash", Window: 1_000_000, In: .15, Read: .003, Write: .15, Out: .60, TTL: 3600, Priced: true, Vendor: 2}}},
	}
	out := map[string]Pool{}
	for _, p := range list {
		out[p.Name] = p
	}
	return out
}
