package actr

import (
	"encoding/json"
	"math"
	"os"
	"testing"
)

func read(t *testing.T, path string, v any) {
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if err := json.Unmarshal(b, v); err != nil {
		t.Fatal(err)
	}
}

// The policies compute the forecast that was fitted and scored in Python.
func TestForecastMatchesTheFit(t *testing.T) {
	var r Risk
	read(t, "../../tests/testdata/risk.json", &r)
	var rows []struct {
		Est, Added, Loops, Room int
		Growth                  []int
		Curve, Session, Rich    float64
	}
	read(t, "../../tests/testdata/forecast.json", &rows)
	for i, c := range rows {
		var l Loops
		for k, g := range c.Growth {
			l.Growth[(c.Loops-len(c.Growth)+k)%8] = int32(g)
		}
		l.N, l.added = c.Loops, int32(c.Added)
		for name, v := range map[string][2]float64{"curve": {r.Curve(c.Room), c.Curve}, "session": {r.Session(&l, 8, c.Room), c.Session}, "rich": {r.Rich(&l, c.Est, c.Room), c.Rich}} {
			if math.Abs(v[0]-v[1]) > 1e-9 {
				t.Errorf("row %d %s: %g, the fit gives %g", i, name, v[0], v[1])
			}
		}
	}
}

// See and Begin give the statistics that cmdStarts exports.
func TestLoopsTrackGrowth(t *testing.T) {
	var l Loops
	for _, q := range []struct {
		in   int
		tool bool
	}{{100, false}, {400, true}, {900, true}, {950, false}, {300, false}, {5000, true}} {
		l.See(&Obs{Est: q.in, Tool: q.tool})
	}
	l.Begin(&Obs{Est: 7000})
	if l.N != 3 || l.Growth[0] != 800 || l.Growth[1] != 0 || l.Growth[2] != 4700 || l.Length[0] != 3 || l.added != 2000 || l.Total != 6 {
		t.Errorf("got %+v", l)
	}
}
