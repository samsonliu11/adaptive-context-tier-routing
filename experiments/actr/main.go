// Command actr replays agent sessions under context-tier policies. It calls no
// network service and no model.
package main

import (
	"encoding/csv"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"slices"
	"strconv"
	"strings"
	"sync"

	"actr/algorithms"
	"actr/simulator"
	"actr/src/actr"
)

func main() {
	cmds := map[string]func([]string){"run": cmdRun, "starts": cmdStarts, "timeline": cmdTimeline, "overhead": cmdOverhead, "throughput": cmdThroughput, "memory": cmdMemory, "adversary": cmdAdversary}
	if len(os.Args) < 2 || cmds[os.Args[1]] == nil {
		fmt.Fprintln(os.Stderr, "usage: actr run|starts|timeline|overhead|throughput|memory|adversary [flags]")
		os.Exit(2)
	}
	cmds[os.Args[1]](os.Args[2:])
}

func check(err error) {
	if err != nil {
		fmt.Fprintln(os.Stderr, "actr:", err)
		os.Exit(1)
	}
}

func readJSON(path string, v any) {
	if path == "" {
		return
	}
	b, err := os.ReadFile(path)
	check(err)
	check(json.Unmarshal(b, v))
}

// data selects the sessions a command works on.
type data struct {
	trace, splits, scenario         string
	first, seeds, sessions, reserve int
	restore                         bool
	workers                         int
}

func (d *data) flags(f *flag.FlagSet) {
	f.StringVar(&d.trace, "trace", "", "feature file; empty = synthetic sessions")
	f.StringVar(&d.splits, "splits", "", "comma-separated splits of the trace; empty = all")
	f.StringVar(&d.scenario, "scenario", "", "only the synthetic scenarios with this prefix")
	f.IntVar(&d.first, "first", 1000, "first synthetic seed; tuning uses 1000 to 1999")
	f.IntVar(&d.seeds, "seeds", 10, "synthetic seeds")
	f.IntVar(&d.sessions, "sessions", 20, "synthetic sessions per seed and scenario")
	f.IntVar(&d.reserve, "reserve", 32_000, "trace output reserve")
	f.BoolVar(&d.restore, "restore", false, "undo the client's own compactions inside tool loops")
	f.IntVar(&d.workers, "workers", 4, "parallel sessions")
}

type item struct {
	scenario, cluster string
	s                 simulator.Session
}

func (d *data) load() []item {
	var out []item
	if d.trace != "" {
		ts, err := simulator.LoadTrace(d.trace, d.reserve, d.restore)
		check(err)
		for _, t := range ts {
			if d.splits == "" || slices.Contains(strings.Split(d.splits, ","), t.Split) {
				out = append(out, item{t.Split, t.Group, t.Session})
			}
		}
		return out
	}
	for _, name := range simulator.Scenarios {
		if !strings.HasPrefix(name, d.scenario) {
			continue
		}
		for seed := d.first; seed < d.first+d.seeds; seed++ {
			for k := range d.sessions {
				out = append(out, item{name, strconv.Itoa(seed), simulator.Generate(name, uint64(seed), k)})
			}
		}
	}
	return out
}

func parallel(workers, n int, f func(i int)) {
	var wg sync.WaitGroup
	next := make(chan int)
	for range workers {
		wg.Add(1)
		go func() {
			defer wg.Done()
			for i := range next {
				f(i)
			}
		}()
	}
	for i := range n {
		next <- i
	}
	close(next)
	wg.Wait()
}

// variant is one policy configuration under test.
type variant struct {
	Policy, Label string
	algorithms.Params
}

// choice holds the flags that select policies and their evidence.
type choice struct{ policies, tuned, variants, risk, client string }

func (c *choice) flags(f *flag.FlagSet) {
	f.StringVar(&c.policies, "policies", "", "comma-separated policies; empty = all")
	f.StringVar(&c.tuned, "tuned", "", "JSON object of policy parameters")
	f.StringVar(&c.variants, "variants", "", "JSON list of variants; replaces -policies")
	f.StringVar(&c.risk, "risk", "", "JSON overflow forecast")
	f.StringVar(&c.client, "client", "", "JSON client behaviour; empty = v0.1's assumptions")
}

func (c *choice) options() simulator.Options {
	opt := simulator.Options{Lock: true, Client: simulator.V01, Risk: &actr.Risk{}}
	readJSON(c.risk, opt.Risk)
	readJSON(c.client, &opt.Client)
	return opt
}

func (c *choice) specs() (list []algorithms.Spec, label []string) {
	par := map[string]algorithms.Params{}
	readJSON(c.tuned, &par)
	all := algorithms.Specs(par)
	find := func(name string) algorithms.Spec {
		i := slices.IndexFunc(all, func(s algorithms.Spec) bool { return s.Name == name })
		if i < 0 {
			check(fmt.Errorf("unknown policy %q", name))
		}
		return all[i]
	}
	if c.variants != "" {
		var vs []variant
		readJSON(c.variants, &vs)
		for _, v := range vs {
			sp := find(v.Policy)
			sp.Par = v.Params
			list, label = append(list, sp), append(label, v.Label)
		}
		return list, label
	}
	if c.policies == "" {
		return all, make([]string, len(all))
	}
	for _, n := range strings.Split(c.policies, ",") {
		list, label = append(list, find(n)), append(label, "")
	}
	return list, label
}

var header = strings.Split("scenario,cluster,session,pool,policy,label,sessions,completed,requests,decisions,failed,forced,unavoidable,truncated,"+
	"switches,oscillations,promotions,demotions,violations,forecasts,asked,tokens_in,tokens_read,tokens_out,cost,summary,invalidation,latency", ",")

func add(r, o *simulator.Result) {
	r.Sessions++
	if o.Failed == 0 {
		r.Completed++
	}
	r.Requests += o.Requests
	r.Decisions += o.Decisions
	r.Failed += o.Failed
	r.Forced += o.Forced
	r.Unavoidable += o.Unavoidable
	r.Truncated += o.Truncated
	r.Switches += o.Switches
	r.Oscillations += o.Oscillations
	r.Promotions += o.Promotions
	r.Demotions += o.Demotions
	r.Violations += o.Violations
	r.Forecasts += o.Forecasts
	r.Asked += o.Asked
	r.TokensIn += o.TokensIn
	r.TokensRead += o.TokensRead
	r.TokensOut += o.TokensOut
	r.Cost += o.Cost
	r.Summary += o.Summary
	r.Invalidation += o.Invalidation
	r.Latency += o.Latency
}

func row(r *simulator.Result) []string {
	var out []string
	for _, v := range []int{r.Sessions, r.Completed, r.Requests, r.Decisions, r.Failed, r.Forced, r.Unavoidable, r.Truncated, r.Switches, r.Oscillations,
		r.Promotions, r.Demotions, r.Violations, r.Forecasts, r.Asked, r.TokensIn, r.TokensRead, r.TokensOut} {
		out = append(out, strconv.Itoa(v))
	}
	for _, v := range []float64{r.Cost, r.Summary, r.Invalidation, r.Latency} {
		out = append(out, strconv.FormatFloat(v, 'g', 9, 64))
	}
	return out
}

func cmdRun(args []string) {
	f := flag.NewFlagSet("run", flag.ExitOnError)
	var d data
	var c choice
	d.flags(f)
	c.flags(f)
	pool := f.String("pools", "", "comma-separated pools; empty = the scenario's own")
	lock := f.Bool("lock", true, "tool loops stay on the model that started them")
	exact := f.Bool("exact", false, "policies see true cache coverage")
	keep := f.Bool("keep", false, "refused requests are counted and lose no history")
	oracleN := f.Int("oracle", 0, "add the offline oracle N, up to this many states per session")
	loss := f.String("loss", "", "comma-separated USD values given to every policy with a loss, and to the oracle; empty = each policy's own")
	by := f.String("by", "session", "a row per session, or per cluster (seed, or trace group)")
	out := f.String("out", "", "output CSV")
	check(f.Parse(args))

	opt := c.options()
	opt.Lock, opt.ExactCov, opt.Keep = *lock, *exact, *keep
	specs, labels := c.specs()
	type cellSpec struct {
		algorithms.Spec
		label string
		loss  float64
	}
	var list []cellSpec
	losses := []float64{-1}
	if *loss != "" {
		losses = losses[:0]
		for _, s := range strings.Split(*loss, ",") {
			v, err := strconv.ParseFloat(s, 64)
			check(err)
			losses = append(losses, v)
		}
	}
	for i, sp := range specs {
		for j, l := range losses {
			cs := cellSpec{sp, labels[i], l}
			if l >= 0 {
				if sp.Par.Loss == 0 { // the policy does not know the loss
					if j > 0 {
						break
					}
				} else {
					cs.Par.Loss = l
					cs.label = strings.TrimPrefix(cs.label+" loss="+strconv.FormatFloat(l, 'g', -1, 64), " ")
				}
			}
			list = append(list, cs)
		}
	}
	items, ps := d.load(), simulator.Pools()
	type key struct{ scenario, cluster, session, pool, policy, label string }
	type cell struct {
		key
		simulator.Result
	}
	var mu sync.Mutex
	sums := map[key]*simulator.Result{}
	place := map[key]int{}
	done, next := map[int][]cell{}, 0
	parallel(d.workers, len(items), func(i int) {
		it := &items[i]
		names := []string{simulator.ScenarioPool(it.scenario)}
		if *pool != "" {
			names = strings.Split(*pool, ",")
		}
		id := it.s.ID
		if *by == "cluster" {
			id = ""
		}
		var cells []cell
		for _, name := range names {
			p, ok := ps[name]
			if !ok {
				check(fmt.Errorf("unknown pool %q", name))
			}
			for _, sp := range list {
				r := simulator.Run(&it.s, p, func(e *actr.Env, seed uint64) actr.Policy { return sp.New(e, sp.Par, seed) }, opt, nil)
				cells = append(cells, cell{key{it.scenario, it.cluster, id, name, sp.Name, sp.label}, r})
			}
			if *oracleN > 0 {
				for _, l := range losses {
					v := max(l, 0)
					cells = append(cells, cell{key{it.scenario, it.cluster, id, name, "N-oracle", "loss=" + strconv.FormatFloat(v, 'g', -1, 64)},
						simulator.Result{Requests: len(it.s.Reqs), Cost: simulator.Optimum(&it.s, p, opt.Lock, v, *oracleN)}})
				}
			}
		}
		mu.Lock()
		defer mu.Unlock()
		// Add in input order: the last digit of a sum depends on the order.
		for done[i] = cells; done[next] != nil; next++ {
			for j := range done[next] {
				c := &done[next][j]
				if sums[c.key] == nil {
					sums[c.key], place[c.key] = &simulator.Result{}, next*1000+j
				}
				add(sums[c.key], &c.Result)
			}
			delete(done, next)
		}
	})
	order := make([]key, 0, len(sums))
	for k := range sums {
		order = append(order, k)
	}
	slices.SortFunc(order, func(a, b key) int { return place[a] - place[b] })
	w := os.Stdout
	if *out != "" {
		var err error
		w, err = os.Create(*out)
		check(err)
		defer w.Close()
	}
	cw := csv.NewWriter(w)
	check(cw.Write(header))
	for _, k := range order {
		check(cw.Write(append([]string{k.scenario, k.cluster, k.session, k.pool, k.policy, k.label}, row(sums[k])...)))
	}
	cw.Flush()
	check(cw.Error())
}
