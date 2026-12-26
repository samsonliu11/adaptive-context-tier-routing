package simulator

import (
	"compress/gzip"
	"encoding/csv"
	"fmt"
	"io"
	"os"
	"strconv"
)

// Trace is a recorded session with the split and group it belongs to.
type Trace struct {
	Session
	Group, Split string
}

// LoadTrace reads a feature file made by datasets/build.py. With restore, the
// tokens the client's own compaction took from a running tool loop are added
// back until the loop ends, as if the client had been told of no limit.
func LoadTrace(path string, reserve int, restore bool) ([]Trace, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	z, err := gzip.NewReader(f)
	if err != nil {
		return nil, err
	}
	c := csv.NewReader(z)
	c.ReuseRecord = true
	head, err := c.Read()
	if err != nil {
		return nil, err
	}
	at := map[string]int{}
	for i, n := range head {
		at[n] = i
	}
	var out []Trace
	var bad error
	num := func(row []string, name string) float64 {
		v, err := strconv.ParseFloat(row[at[name]], 64)
		if err != nil && bad == nil {
			bad = fmt.Errorf("%s: %s: %w", path, name, err)
		}
		return v
	}
	extra := 0
	for {
		row, err := c.Read()
		if err == io.EOF {
			return out, bad
		}
		if err != nil {
			return nil, err
		}
		if len(out) == 0 || out[len(out)-1].ID != row[at["session"]] {
			out = append(out, Trace{Session: Session{ID: string([]byte(row[at["session"]]))}, Group: string([]byte(row[at["group"]])), Split: string([]byte(row[at["split"]]))})
			extra = 0
		}
		s := &out[len(out)-1]
		q := Request{T: num(row, "t"), Dur: num(row, "dur"), In: int(num(row, "tokens_in")), Out: int(num(row, "tokens_out")), LCP: int(num(row, "lcp")),
			Reserve: reserve, Est: 1, Parent: len(s.Reqs) - 1, Compact: num(row, "compact") > 0}
		q.Tool = q.Parent >= 0 && num(row, "start") == 0
		if restore {
			switch {
			case !q.Tool:
				extra = 0
			case q.Compact:
				last := s.Reqs[q.Parent].In
				extra = max(extra, last-q.In)
				q.LCP = last - extra
			}
			q.In += extra
			if q.Tool {
				q.LCP = min(q.LCP+extra, s.Reqs[q.Parent].In)
			}
		}
		s.Reqs = append(s.Reqs, q)
	}
}
