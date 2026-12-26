package main

import (
	"bufio"
	"flag"
	"fmt"
	"os"

	"actr/src/actr"
)

// cmdStarts writes one row per tool loop: the forecast's inputs at its start,
// how far it then grew the prompt, and whether the client compacted inside it.
// Policies never see the last two.
func cmdStarts(args []string) {
	f := flag.NewFlagSet("starts", flag.ExitOnError)
	var d data
	d.flags(f)
	out := f.String("out", "", "output CSV")
	check(f.Parse(args))
	file := os.Stdout
	if *out != "" {
		var err error
		file, err = os.Create(*out)
		check(err)
		defer file.Close()
	}
	w := bufio.NewWriter(file)
	defer w.Flush()
	fmt.Fprintln(w, "split,group,session,i,est,added,loops,growth,cut,length,g1,g2,g3,g4,g5,g6,g7,g8,l1,l2,l3,l4,l5,l6,l7,l8")
	for _, it := range d.load() {
		var l actr.Loops
		reqs := it.s.Reqs
		end, peak, cut := make([]int, len(reqs)), make([]int, len(reqs)), make([]bool, len(reqs))
		for i := len(reqs) - 1; i >= 0; i-- {
			end[i], peak[i] = max(end[i], i), max(peak[i], reqs[i].In)
			if reqs[i].Tool {
				p := reqs[i].Parent
				end[p], peak[p], cut[p] = max(end[p], end[i]), max(peak[p], peak[i]), cut[p] || cut[i] || reqs[i].Compact
			}
		}
		last := 0
		for i, q := range reqs {
			o := actr.Obs{Est: q.In, Tool: q.Tool}
			l.Begin(&o)
			if !q.Tool {
				c := 0
				if cut[i] {
					c = 1
				}
				fmt.Fprintf(w, "%s,%s,%s,%d,%d,%d,%d,%d,%d,%d", it.scenario, it.cluster, it.s.ID, i, q.In, max(q.In-last, 0), l.N, peak[i]-q.In, c, end[i]-i+1)
				for k := range 8 { // latest first
					v := int32(-1)
					if k < l.Held() {
						v = l.Growth[(l.N-1-k)%8]
					}
					fmt.Fprintf(w, ",%d", v)
				}
				for k := range 8 {
					v := int32(-1)
					if k < l.Held() {
						v = l.Length[(l.N-1-k)%8]
					}
					fmt.Fprintf(w, ",%d", v)
				}
				fmt.Fprintln(w)
			}
			l.See(&o)
			last = q.In
		}
	}
}

func cmdTimeline([]string)   {}
func cmdOverhead([]string)   {}
func cmdThroughput([]string) {}
func cmdAdversary([]string)  {}
