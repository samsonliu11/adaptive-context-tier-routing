// Command actr simulates context-tier routing policies for long agent
// sessions. It calls no network service and no model.
package main

import (
	"encoding/csv"
	"encoding/json"
	"flag"
	"fmt"
	"math"
	"math/rand/v2"
	"os"
	"runtime"
	"slices"
	"strconv"
	"strings"
	"sync"
	"time"
	"unsafe"
)

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintln(os.Stderr, "usage: actr run|prior|calibrate|timeline|overhead|throughput|adversary [flags]")
		os.Exit(2)
	}
	cmd := map[string]func([]string){
		"run": cmdRun, "prior": cmdPrior, "calibrate": cmdCalibrate, "timeline": cmdTimeline, "overhead": cmdOverhead, "throughput": cmdThroughput, "adversary": cmdAdversary,
	}[os.Args[1]]
	if cmd == nil {
		fmt.Fprintln(os.Stderr, "unknown command", os.Args[1])
		os.Exit(2)
	}
	cmd(os.Args[2:])
}

// data selects the sessions a command works on.
type data struct {
	set, split, trace, scenario string
	seeds, sessions, reserve    int
	gap                         float64
}

func (d *data) flags(f *flag.FlagSet) {
	f.StringVar(&d.set, "set", "synth", "synth or trace")
	f.StringVar(&d.split, "split", "dev", "dev or eval; the two never share a session")
	f.StringVar(&d.trace, "trace", "data/trace_features.csv.gz", "extracted trace features")
	f.StringVar(&d.scenario, "scenario", "", "only the scenarios with this prefix")
	f.IntVar(&d.seeds, "seeds", 10, "synthetic seeds")
	f.IntVar(&d.sessions, "sessions", 20, "synthetic sessions per seed and scenario")
	f.IntVar(&d.reserve, "reserve", 32_000, "trace output reserve")
	f.Float64Var(&d.gap, "gap", 10, "trace: longest pause in seconds before a tool turn")
}

type item struct {
	scenario, cluster string
	s                 Session
}

// load returns the split's sessions. Development seeds start at 1000,
// evaluation seeds at 2000.
func (d *data) load() []item {
	var out []item
	if d.set == "trace" {
		for _, s := range loadTrace(d.trace, d.reserve, d.gap) {
			id, _, _ := strings.Cut(s.ID, "/")
			if devSession(id) == (d.split == "dev") {
				out = append(out, item{"trace", id, s})
			}
		}
		return out
	}
	base := 1000
	if d.split != "dev" {
		base = 2000
	}
	for _, name := range scenarios {
		if !strings.HasPrefix(name, d.scenario) {
			continue
		}
		for seed := base; seed < base+d.seeds; seed++ {
			for k := range d.sessions {
				out = append(out, item{name, strconv.Itoa(seed), generate(name, uint64(seed), k)})
			}
		}
	}
	return out
}

func readJSON(path string, v any) {
	if path == "" {
		return
	}
	b, err := os.ReadFile(path)
	check(err)
	check(json.Unmarshal(b, v))
}

// variant is one policy configuration under test.
type variant struct {
	Policy, Label string
	Params
}

// parallel calls f for 0..n-1 on all but a few cores.
func parallel(n int, f func(i int)) {
	var wg sync.WaitGroup
	next := make(chan int)
	for range max(1, runtime.NumCPU()-4) {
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

var header = strings.Split("scenario,cluster,session,pool,policy,label,sessions,completed,requests,decisions,failed,forced,unavoidable,truncated,"+
	"switches,oscillations,promotions,demotions,violations,evals,within_budget,cost,invalidation,latency,summary", ",")

// add sums another session into r.
func (r *Result) add(o *Result) {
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
	r.Evals += o.Evals
	r.WithinBudget += o.WithinBudget
	r.Cost += o.Cost
	r.Invalidation += o.Invalidation
	r.Latency += o.Latency
	r.Summary += o.Summary
}

func (r *Result) row() []string {
	var out []string
	for _, v := range []int{r.Sessions, r.Completed, r.Requests, r.Decisions, r.Failed, r.Forced, r.Unavoidable, r.Truncated, r.Switches,
		r.Oscillations, r.Promotions, r.Demotions, r.Violations, r.Evals, r.WithinBudget} {
		out = append(out, strconv.Itoa(v))
	}
	for _, v := range []float64{r.Cost, r.Invalidation, r.Latency, r.Summary} {
		out = append(out, strconv.FormatFloat(v, 'g', 8, 64))
	}
	return out
}

func cmdRun(args []string) {
	f := flag.NewFlagSet("run", flag.ExitOnError)
	var d data
	d.flags(f)
	pool := f.String("pools", "", "comma-separated pools; empty = the scenario's own")
	lock := f.Bool("lock", true, "tool loops stay on the model that started them")
	exact := f.Bool("exact", false, "policies see true cache coverage")
	keep := f.Bool("keep", false, "refused requests cost the penalty and lose no history")
	oracleN := f.Int("oracle", 0, "add the offline oracle, up to this many states per session")
	budget := f.Float64("budget", 1, "session budget in USD")
	policies := f.String("policies", "", "comma-separated policies; empty = all")
	tuned := f.String("tuned", "", "JSON object of policy parameters")
	variants := f.String("variants", "", "JSON list of variants; replaces -policies")
	prior := f.String("prior", "", "JSON prior")
	by := f.String("by", "session", "a row per session or per cluster (seed, or trace session)")
	out := f.String("out", "", "output CSV")
	f.Float64Var(&compactionUSD, "compaction", compactionUSD, "assumed USD loss of a forced compaction")
	check(f.Parse(args))

	var pr Prior
	readJSON(*prior, &pr)
	par := map[string]Params{}
	readJSON(*tuned, &par)
	all := specs(par)
	var list []Spec
	label := []string{}
	if *variants != "" {
		var vs []variant
		readJSON(*variants, &vs)
		for _, v := range vs {
			i := slices.IndexFunc(all, func(s Spec) bool { return s.Name == v.Policy })
			sp := all[i]
			sp.Par = v.Params
			list, label = append(list, sp), append(label, v.Label)
		}
	} else {
		for _, sp := range all {
			if *policies == "" || slices.Contains(strings.Split(*policies, ","), sp.Name) {
				list, label = append(list, sp), append(label, "")
			}
		}
	}
	opt := Options{Lock: *lock, ExactCov: *exact, Keep: *keep, Budget: *budget}
	items, ps := d.load(), pools()
	type key struct{ scenario, cluster, session, pool, policy, label string }
	type cell struct {
		key
		Result
	}
	cells := make([][]cell, len(items))
	parallel(len(items), func(i int) {
		it := &items[i]
		names := []string{scenarioPool(it.scenario)}
		if *pool != "" {
			names = strings.Split(*pool, ",")
		}
		id := it.s.ID
		if *by == "cluster" {
			id = ""
		}
		put := func(name, policy, label string, r Result) {
			cells[i] = append(cells[i], cell{key{it.scenario, it.cluster, id, name, policy, label}, r})
		}
		for _, name := range names {
			p := ps[name]
			for j, sp := range list {
				put(name, sp.Name, label[j], run(&it.s, p, sp, pr, opt, nil))
			}
			if *oracleN > 0 {
				put(name, "Z-oracle", "", Result{Requests: len(it.s.Reqs), Cost: optimum(&it.s, p, opt, *oracleN)})
			}
		}
	})
	sums := map[key]*Result{}
	var order []key
	for _, cs := range cells {
		for i := range cs {
			c := &cs[i]
			if sums[c.key] == nil {
				sums[c.key] = &Result{}
				order = append(order, c.key)
			}
			sums[c.key].add(&c.Result)
		}
	}
	w := os.Stdout
	if *out != "" {
		var err error
		w, err = os.Create(*out)
		check(err)
		defer w.Close()
	}
	c := csv.NewWriter(w)
	check(c.Write(header))
	for _, k := range order {
		check(c.Write(append([]string{k.scenario, k.cluster, k.session, k.pool, k.policy, k.label}, sums[k].row()...)))
	}
	c.Flush()
	check(c.Error())
}

// cmdPrior writes 16 quantile points of tool-loop growth on development data.
func cmdPrior(args []string) {
	f := flag.NewFlagSet("prior", flag.ExitOnError)
	var d data
	d.flags(f)
	check(f.Parse(args))
	if d.split != "dev" {
		check(fmt.Errorf("a prior may only use the development split"))
	}
	var growth []int
	for _, it := range d.load() {
		reqs := it.s.Reqs
		start, peak := make([]int, len(reqs)), make([]int, len(reqs))
		for i, q := range reqs { // root of each loop
			start[i] = i
			if q.Tool {
				start[i] = start[q.Parent]
			}
			peak[start[i]] = max(peak[start[i]], q.In)
		}
		for i, q := range reqs {
			if start[i] == i && (q.Parent >= 0 || q.In >= auxLen) {
				growth = append(growth, peak[i]-q.In)
			}
		}
	}
	slices.Sort(growth)
	var p Prior
	for i := range 16 {
		p.Growth = append(p.Growth, growth[(2*i+1)*len(growth)/32])
	}
	for i := range 11 {
		k, _ := slices.BinarySearch(growth, 1024<<i+1)
		p.Tail = append(p.Tail, math.Round(1e5*float64(len(growth)-k)/float64(len(growth)))/1e5)
	}
	b, err := json.Marshal(p)
	check(err)
	fmt.Println(string(b))
}

// cmdCalibrate compares the overflow forecast at the start of every tool loop
// with what the loop then did, whatever model would have served it.
func cmdCalibrate(args []string) {
	f := flag.NewFlagSet("calibrate", flag.ExitOnError)
	var d data
	d.flags(f)
	prior := f.String("prior", "", "JSON prior")
	weight := f.Float64("weight", 8, "loops the prior counts for")
	check(f.Parse(args))
	var pr Prior
	readJSON(*prior, &pr)
	fmt.Println("cluster,window,bin,n,predicted,observed")
	type cell struct {
		cluster     string
		window, bin int
	}
	sum := map[cell][3]float64{}
	var order []cell
	for _, it := range d.load() {
		var l loops
		reqs := it.s.Reqs
		peak := make([]int, len(reqs)) // of the rest of each request's loop
		for i := len(reqs) - 1; i >= 0; i-- {
			peak[i] = max(peak[i], reqs[i].In)
			if q := reqs[i]; q.Tool {
				peak[q.Parent] = max(peak[q.Parent], peak[i])
			}
		}
		for i, q := range reqs {
			o := Obs{Est: q.In, Tool: q.Tool, Aux: q.Parent < 0 && i > 0 && q.In < auxLen}
			l.begin(&o)
			if !o.Tool && !o.Aux {
				for _, w := range []int{k128, 200_000, k256, 400_000} {
					room := w - q.Reserve - q.In
					if room < 0 {
						continue
					}
					p := l.overflow(&pr, *weight, room)
					c := cell{it.cluster, w, min(int(-math.Log2(max(p, 1e-9))), 9)}
					v, ok := sum[c]
					if !ok {
						order = append(order, c)
					}
					v[0]++
					v[1] += p
					if peak[i]-q.In > room {
						v[2]++
					}
					sum[c] = v
				}
			}
			l.see(&o)
		}
	}
	for _, c := range order {
		v := sum[c]
		fmt.Printf("%s,%d,%d,%.0f,%.5f,%.0f\n", c.cluster, c.window, c.bin, v[0], v[1], v[2])
	}
}

// cmdTimeline writes every request of one session under every policy.
func cmdTimeline(args []string) {
	f := flag.NewFlagSet("timeline", flag.ExitOnError)
	var d data
	d.flags(f)
	id := f.String("session", "", "session id")
	pool := f.String("pools", "S-mono", "pool")
	tuned := f.String("tuned", "", "JSON object of policy parameters")
	prior := f.String("prior", "", "JSON prior")
	check(f.Parse(args))
	var pr Prior
	readJSON(*prior, &pr)
	par := map[string]Params{}
	readJSON(*tuned, &par)
	fmt.Println("policy,i,t,tool,model,window,tokens_in,demand,cost,forced")
	for _, it := range d.load() {
		if it.s.ID != *id {
			continue
		}
		p := pools()[*pool]
		for _, sp := range specs(par) {
			run(&it.s, p, sp, pr, Options{Lock: true}, func(i int, st Step) {
				q := it.s.Reqs[i]
				fmt.Printf("%s,%d,%.1f,%t,%s,%d,%d,%d,%.6f,%t\n", sp.Name, i, q.T, q.Tool, p.Models[st.Model].Name, p.Models[st.Model].Window, st.In, st.Demand, st.Cost, st.Forced)
			})
		}
	}
}

// ladder is a pool of n synthetic models with rising windows and prices.
func ladder(n int) Pool {
	p := Pool{Name: "ladder" + strconv.Itoa(n)}
	for i := range n {
		x := float64(i) / float64(n-1)
		p.Models = append(p.Models, synth("m"+strconv.Itoa(i), int(k32*math.Pow(32, x)), .1*math.Pow(20, x), i%4))
	}
	return p
}

// cmdOverhead measures, on this machine, the time one decision and one receipt
// take and the memory a session's policy state holds.
func cmdOverhead(args []string) {
	f := flag.NewFlagSet("overhead", flag.ExitOnError)
	tuned := f.String("tuned", "", "JSON object of policy parameters")
	prior := f.String("prior", "", "JSON prior")
	n := f.Int("n", 200_000, "timed decisions per cell")
	held := f.Int("held", 50_000, "sessions held for the memory measurement")
	check(f.Parse(args))
	var pr Prior
	readJSON(*prior, &pr)
	par := map[string]Params{}
	readJSON(*tuned, &par)
	var floor []float64
	for range *n {
		t := time.Now()
		floor = append(floor, float64(time.Since(t).Nanoseconds()))
	}
	slices.Sort(floor)
	fmt.Println("policy,candidates,n,p50_ns,p95_ns,p99_ns,mean_ns,bytes_per_session,timer_p50_ns")
	for _, cand := range []int{2, 4, 8, 16, 32} {
		p := ladder(cand)
		env := &Env{Models: p.Models, Known: uint32(1<<cand - 1), Lock: true, Prior: pr}
		for _, sp := range specs(par) {
			r := rand.New(rand.NewPCG(1, uint64(cand)))
			ns := make([]float64, 0, *n)
			pol := sp.New(env, sp.Par, 1)
			ctx, now := 20_000, 0.0
			warm := [maxModels]int{}
			o := Obs{Held: -1}
			for i := range *n {
				if i%200 == 0 {
					pol, ctx, warm, o.Held = sp.New(env, sp.Par, uint64(i)), 20_000, [maxModels]int{}, -1
				}
				now += 5
				if ctx += r.IntN(6000); ctx > 400_000 {
					ctx = 25_000
				}
				o = Obs{Now: now, Est: ctx, Reserve: 8192, Held: o.Held, Tool: false, Cov: warm}
				for m := range p.Models {
					if ctx+8192 <= p.Models[m].Window {
						o.Feasible |= 1 << m
					}
				}
				t := time.Now()
				m := pol.Choose(&o)
				pol.Served(&o, m, ctx, min(warm[m], ctx), 500)
				ns = append(ns, float64(time.Since(t).Nanoseconds()))
				warm[m], o.Held = ctx, m
			}
			sum := 0.0
			for _, v := range ns {
				sum += v
			}
			slices.Sort(ns)
			q := func(x float64) float64 { return ns[int(x*float64(len(ns)-1))] }
			keep := make([]Policy, *held)
			var a, b runtime.MemStats
			runtime.GC()
			runtime.ReadMemStats(&a)
			for i := range keep {
				keep[i] = sp.New(env, sp.Par, uint64(i))
			}
			runtime.GC()
			runtime.ReadMemStats(&b)
			fmt.Printf("%s,%d,%d,%.0f,%.0f,%.0f,%.1f,%.0f,%.0f\n", sp.Name, cand, *n, q(.5), q(.95), q(.99), sum/float64(len(ns)),
				max(0, float64(int64(b.HeapAlloc)-int64(a.HeapAlloc)))/float64(*held), floor[len(floor)/2])
			runtime.KeepAlive(keep)
		}
	}
	fmt.Fprintf(os.Stderr, "release state %d bytes, env %d bytes, %s %s/%s\n", unsafe.Sizeof(release{}), unsafe.Sizeof(Env{}), runtime.Version(), runtime.GOOS, runtime.GOARCH)
}

// cmdThroughput measures decisions per second against a locked, sharded session
// store, the way a router would keep the state.
func cmdThroughput(args []string) {
	f := flag.NewFlagSet("throughput", flag.ExitOnError)
	tuned := f.String("tuned", "", "JSON object of policy parameters")
	prior := f.String("prior", "", "JSON prior")
	n := f.Int("n", 1_000_000, "decisions per cell")
	check(f.Parse(args))
	var pr Prior
	readJSON(*prior, &pr)
	par := map[string]Params{}
	readJSON(*tuned, &par)
	p := pools()["S-mono"]
	env := &Env{Models: p.Models, Known: 0b1111, Lock: true, Prior: pr}
	type entry struct {
		pol  Policy
		ctx  int
		held int
		warm [maxModels]int
	}
	const shards = 64
	fmt.Println("policy,sessions,workers,decisions,decisions_per_second")
	for _, sp := range specs(par) {
		if !slices.Contains([]string{"A-widest", "V-utility", "W-utility+risk", "H-voc", "I-release"}, sp.Name) {
			continue
		}
		for _, sessions := range []int{1000, 10_000, 50_000} {
			var mu [shards]sync.Mutex
			var store [shards]map[int]*entry
			for i := range store {
				store[i] = map[int]*entry{}
			}
			for i := range sessions {
				store[i%shards][i] = &entry{pol: sp.New(env, sp.Par, uint64(i)), ctx: 20_000, held: -1}
			}
			for _, workers := range []int{1, 2, 4, 8} {
				start := time.Now()
				var wg sync.WaitGroup
				for g := range workers {
					wg.Add(1)
					go func() {
						defer wg.Done()
						r := rand.New(rand.NewPCG(uint64(g), 5))
						for i := range *n / workers {
							id := r.IntN(sessions)
							mu[id%shards].Lock()
							e := store[id%shards][id]
							if e.ctx += r.IntN(6000); e.ctx > 400_000 {
								e.ctx = 25_000
							}
							o := Obs{Now: float64(i), Est: e.ctx, Reserve: 8192, Held: e.held, Cov: e.warm}
							o.Feasible = holding(p.Models, 0b1111, e.ctx+8192)
							m := e.pol.Choose(&o)
							e.pol.Served(&o, m, e.ctx, min(e.warm[m], e.ctx), 500)
							e.warm[m], e.held = e.ctx, m
							mu[id%shards].Unlock()
						}
					}()
				}
				wg.Wait()
				fmt.Printf("%s,%d,%d,%d,%.0f\n", sp.Name, sessions, workers, *n, float64(*n)/time.Since(start).Seconds())
			}
		}
	}
}

// phases builds a session of independent instructions that alternates between
// a wide and a narrow demand; each entry is a phase length in requests.
func phases(wide, narrow int, step float64, lens []int) Session {
	s := Session{ID: "phases"}
	t := 0.0
	for p, n := range lens {
		in := wide
		if p%2 == 1 {
			in = narrow
		}
		for range n {
			i := len(s.Reqs)
			q := Request{T: t, Dur: 1, In: in, Out: 500, Reserve: 8192, Est: 1, Parent: i - 1}
			if i > 0 {
				q.LCP = min(in, s.Reqs[i-1].In)
			}
			s.Reqs = append(s.Reqs, q)
			t += step
		}
	}
	return s
}

// cmdAdversary searches for the request sequence that costs each policy most
// against the offline optimum: one adversary that raises demand as soon as
// the policy steps down, and random phase lengths.
func cmdAdversary(args []string) {
	f := flag.NewFlagSet("adversary", flag.ExitOnError)
	tuned := f.String("tuned", "", "JSON object of policy parameters")
	prior := f.String("prior", "", "JSON prior")
	tries := f.Int("tries", 1500, "random phase sequences")
	check(f.Parse(args))
	var pr Prior
	readJSON(*prior, &pr)
	par := map[string]Params{}
	readJSON(*tuned, &par)
	list := specs(par)
	for _, lam := range []float64{.125, .25, .5, 1} {
		base := list[len(list)-1]
		base.Name, base.Par.Lambda = fmt.Sprintf("I-release λ=%g", lam), lam
		list = append(list, base)
	}
	opt := Options{Keep: true}
	fmt.Println("pool,policy,adversary,requests,cost,optimum,ratio,phases")
	names := []string{"S-mono", "S-steep", "R-anthropic", "R-openai"}
	r := rand.New(rand.NewPCG(3, 9))
	random := make([][]int, *tries)
	for i := range random {
		mean := math.Exp(r.Float64() * 5)
		for range 1 + r.IntN(6) {
			random[i] = append(random[i], 1+r.IntN(3), 1+int(r.ExpFloat64()*mean)%150)
		}
	}
	demand := func(p Pool) (int, int) { // a window apart, and the prefix visibly survives
		narrow := p.Models[len(p.Models)-2].Window
		return narrow + 60_000, narrow * 7 / 10
	}
	best := make([]float64, len(names)**tries)
	parallel(len(best), func(k int) {
		p := pools()[names[k / *tries]]
		wide, low := demand(p)
		s := phases(wide, low, 5, random[k%*tries])
		best[k] = optimum(&s, p, opt, 1<<20)
	})
	type out struct{ rows []string }
	res := make([]out, len(names)*len(list))
	parallel(len(res), func(k int) {
		pi, sp := k/len(list), list[k%len(list)]
		p := pools()[names[pi]]
		wide, low := demand(p)
		serve := func(lens []int, trace func(int, Step)) (Session, float64) {
			s := phases(wide, low, 5, lens)
			r := run(&s, p, sp, pr, opt, trace)
			return s, r.Cost + compactionUSD*float64(r.Forced+r.Unavoidable)
		}
		emit := func(kind string, lens []int) {
			s, c := serve(lens, nil)
			o := optimum(&s, p, opt, 1<<20)
			res[k].rows = append(res[k].rows, fmt.Sprintf("%s,%s,%s,%d,%.5f,%.5f,%.4f,%s", names[pi], sp.Name, kind, len(s.Reqs), c, o, c/o, strings.Trim(strings.ReplaceAll(fmt.Sprint(lens), " ", "|"), "[]")))
		}
		lens := []int{1}
		for total := 1; total < 300; {
			// The low phase lasts until the policy has stepped down.
			n := 300 - total
			serve(append(slices.Clone(lens), n), func(i int, st Step) {
				if i >= total && p.Models[st.Model].Window < wide {
					n = min(n, i-total+1)
				}
			})
			lens = append(lens, n, 1)
			total += n + 1
		}
		emit("adaptive", lens)
		worst, at := 0.0, 0
		for i, ls := range random {
			if _, c := serve(ls, nil); c/best[pi**tries+i] > worst {
				worst, at = c/best[pi**tries+i], i
			}
		}
		emit("random-worst", random[at])
	})
	for _, r := range res {
		for _, l := range r.rows {
			fmt.Println(l)
		}
	}
}
