package main

import (
	"bufio"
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
	"testing"
	"time"

	"actr/algorithms"
	"actr/simulator"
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

// cmdTimeline writes every request of one session under every chosen policy.
func cmdTimeline(args []string) {
	f := flag.NewFlagSet("timeline", flag.ExitOnError)
	var d data
	var c choice
	d.flags(f)
	c.flags(f)
	id := f.String("session", "", "session id")
	pool := f.String("pools", "S-mono", "pool")
	check(f.Parse(args))
	opt := c.options()
	specs, labels := c.specs()
	fmt.Println("policy,label,i,t,tool,model,window,tokens_in,demand,cost,forced")
	for _, it := range d.load() {
		if it.s.ID != *id {
			continue
		}
		p := simulator.Pools()[*pool]
		for k, sp := range specs {
			simulator.Run(&it.s, p, start(sp), opt, func(i int, st simulator.Step) {
				q := it.s.Reqs[i]
				fmt.Printf("%s,%s,%d,%.1f,%t,%s,%d,%d,%d,%.6f,%t\n", sp.Name, labels[k], i, q.T, q.Tool, p.Models[st.Model].Name, p.Models[st.Model].Window, st.In, st.Demand, st.Cost, st.Forced)
			})
		}
	}
}

func start(sp algorithms.Spec) func(*actr.Env, uint64) actr.Policy {
	return func(e *actr.Env, seed uint64) actr.Policy { return sp.New(e, sp.Par, seed) }
}

// ladder is a pool of n synthetic models with rising windows and prices.
func ladder(n int) actr.Pool {
	p := actr.Pool{Name: "ladder" + strconv.Itoa(n)}
	for i := range n {
		x := float64(i) / float64(n-1)
		in := .1 * math.Pow(20, x)
		p.Models = append(p.Models, actr.Model{Name: "m" + strconv.Itoa(i), Window: int(32_768 * math.Pow(32, x)), In: in, Read: .1 * in, Write: 1.25 * in, Out: 5 * in, TTL: 300, Priced: true, Vendor: i % 4})
	}
	return p
}

// walk feeds a policy a growing and shrinking session of open turns.
type walk struct {
	p    actr.Pool
	env  *actr.Env
	sp   algorithms.Spec
	r    *rand.Rand
	pol  actr.Policy
	o    actr.Obs
	warm [actr.MaxModels]int
	ctx  int
	n    int
}

func (w *walk) next() {
	if w.n%200 == 0 {
		w.pol, w.ctx, w.warm, w.o = w.sp.New(w.env, w.sp.Par, uint64(w.n)), 20_000, [actr.MaxModels]int{}, actr.Obs{Held: -1, Now: w.o.Now}
	}
	w.n++
	if w.ctx += w.r.IntN(6000); w.ctx > 400_000 {
		w.ctx = 25_000
	}
	w.o = actr.Obs{Now: w.o.Now + 5, Est: w.ctx, Reserve: 8192, Held: w.o.Held, Cov: w.warm}
	w.o.Feasible = actr.Holding(w.p.Models, uint32(1<<len(w.p.Models)-1), w.ctx+8192)
}

func (w *walk) decide() {
	m := w.pol.Choose(&w.o)
	w.pol.Served(&w.o, m, w.ctx, min(w.warm[m], w.ctx), 500)
	w.warm[m], w.o.Held = w.ctx, m
}

func (c *choice) walk(p actr.Pool, sp algorithms.Spec, seed uint64) *walk {
	opt := c.options()
	env := &actr.Env{Models: p.Models, Known: uint32(1<<len(p.Models) - 1), Lock: true, Risk: opt.Risk, Truth: func() (int, int) { return 5000, 5 }}
	return &walk{p: p, env: env, sp: sp, r: rand.New(rand.NewPCG(seed, 11))}
}

// cmdOverhead measures, on this machine, the time and allocations of one
// decision and receipt, and the memory of a session's policy state.
func cmdOverhead(args []string) {
	f := flag.NewFlagSet("overhead", flag.ExitOnError)
	var c choice
	c.flags(f)
	n := f.Int("n", 200_000, "timed decisions per cell")
	held := f.Int("held", 20_000, "sessions held for the memory measurement")
	check(f.Parse(args))
	floor := make([]float64, 100_000)
	for i := range floor {
		t := time.Now()
		floor[i] = float64(time.Since(t).Nanoseconds())
	}
	slices.Sort(floor)
	specs, _ := c.specs()
	fmt.Println("policy,candidates,n,p50_ns,p95_ns,p99_ns,p999_ns,mean_ns,allocs,bytes_per_session,timer_p50_ns")
	for _, cand := range []int{2, 4, 8, 16, 32} {
		for _, sp := range specs {
			w := c.walk(ladder(cand), sp, uint64(cand))
			ns := make([]float64, *n)
			var a, b runtime.MemStats
			for i := range ns {
				w.next()
				t := time.Now()
				w.decide()
				ns[i] = float64(time.Since(t).Nanoseconds())
			}
			w.next()
			allocs := testing.AllocsPerRun(1000, w.decide)
			sum := 0.0
			for _, v := range ns {
				sum += v
			}
			slices.Sort(ns)
			q := func(x float64) float64 { return ns[int(x*float64(len(ns)-1))] }
			keep := make([]actr.Policy, *held)
			runtime.GC()
			runtime.ReadMemStats(&a)
			for i := range keep {
				keep[i] = sp.New(w.env, sp.Par, uint64(i))
			}
			runtime.GC()
			runtime.ReadMemStats(&b)
			fmt.Printf("%s,%d,%d,%.0f,%.0f,%.0f,%.0f,%.1f,%.0f,%.0f,%.0f\n", sp.Name, cand, *n, q(.5), q(.95), q(.99), q(.999), sum/float64(len(ns)), allocs,
				max(0, float64(int64(b.HeapAlloc)-int64(a.HeapAlloc)))/float64(*held), floor[len(floor)/2])
			runtime.KeepAlive(keep)
		}
	}
}

// cmdMemory measures the heap that the policies of many sessions hold, by
// number of sessions and by requests served in each.
func cmdMemory(args []string) {
	f := flag.NewFlagSet("memory", flag.ExitOnError)
	var c choice
	c.flags(f)
	check(f.Parse(args))
	specs, _ := c.specs()
	p := simulator.Pools()["S-mono"]
	heap := func() float64 {
		runtime.GC()
		var m runtime.MemStats
		runtime.ReadMemStats(&m)
		return float64(m.HeapAlloc)
	}
	fmt.Println("policy,sessions,requests_per_session,heap_bytes,bytes_per_session")
	for _, sp := range specs {
		for _, size := range [][2]int{{1000, 100}, {10_000, 100}, {50_000, 100}, {200_000, 10}, {2000, 10}, {2000, 100}, {2000, 1000}} {
			keep := make([]actr.Policy, size[0])
			before := heap()
			w := c.walk(p, sp, 1)
			for i := range keep {
				w.n = 0
				for range size[1] {
					w.next() // opens a new session at 0 only
					if w.n == 200 {
						w.n = 1
					}
					w.decide()
				}
				keep[i] = w.pol
			}
			used := max(0, heap()-before)
			fmt.Printf("%s,%d,%d,%.0f,%.0f\n", sp.Name, size[0], size[1], used, used/float64(size[0]))
			runtime.KeepAlive(keep)
		}
	}
}

// cmdThroughput measures decisions per second against a locked, sharded session
// store, the way a router would keep the state.
func cmdThroughput(args []string) {
	f := flag.NewFlagSet("throughput", flag.ExitOnError)
	var c choice
	c.flags(f)
	n := f.Int("n", 1_000_000, "decisions per cell")
	check(f.Parse(args))
	specs, _ := c.specs()
	p := simulator.Pools()["S-mono"]
	const shards = 64
	fmt.Println("policy,sessions,workers,decisions,decisions_per_second")
	for _, sp := range specs {
		for _, sessions := range []int{1000, 10_000, 50_000} {
			for _, workers := range []int{1, 2, 4, 8} {
				var mu [shards]sync.Mutex
				store := make([]*walk, sessions)
				for i := range store {
					store[i] = c.walk(p, sp, uint64(i))
				}
				begin := time.Now()
				var wg sync.WaitGroup
				for g := range workers {
					wg.Add(1)
					go func() {
						defer wg.Done()
						r := rand.New(rand.NewPCG(uint64(g), 5))
						for range *n / workers {
							id := r.IntN(sessions)
							mu[id%shards].Lock()
							store[id].next()
							store[id].decide()
							mu[id%shards].Unlock()
						}
					}()
				}
				wg.Wait()
				fmt.Printf("%s,%d,%d,%d,%.0f\n", sp.Name, sessions, workers, *n, float64(*n)/time.Since(begin).Seconds())
			}
		}
	}
}

// phases builds a session of independent instructions that alternates between
// a wide and a narrow demand; each entry is a phase length in requests.
func phases(wide, narrow int, lens []int) simulator.Session {
	s := simulator.Session{ID: "phases"}
	t := 0.0
	for p, n := range lens {
		in := wide
		if p%2 == 1 {
			in = narrow
		}
		for range n {
			i := len(s.Reqs)
			q := simulator.Request{T: t, Dur: 1, In: in, Out: 500, Reserve: 8192, Est: 1, Parent: i - 1}
			if i > 0 {
				q.LCP = min(in, s.Reqs[i-1].In)
			}
			s.Reqs = append(s.Reqs, q)
			t += 5
		}
	}
	return s
}

// cmdAdversary searches for the demand sequence that costs each policy most
// against the offline optimum: one adversary raises demand as soon as the
// policy steps down, the other tries random phase lengths.
func cmdAdversary(args []string) {
	f := flag.NewFlagSet("adversary", flag.ExitOnError)
	var c choice
	c.flags(f)
	tries := f.Int("tries", 600, "random phase sequences")
	loss := f.Float64("loss", .5, "USD per refused loop")
	workers := f.Int("workers", 4, "parallel searches")
	check(f.Parse(args))
	opt := c.options()
	opt.Keep = true
	specs, _ := c.specs()
	names := []string{"S-mono", "S-two", "R-anthropic-tok30", "R-openai-maxin"}
	r := rand.New(rand.NewPCG(3, 9))
	random := make([][]int, *tries)
	for i := range random {
		mean := math.Exp(r.Float64() * 5)
		for range 1 + r.IntN(6) {
			random[i] = append(random[i], 1+r.IntN(3), 1+int(r.ExpFloat64()*mean)%150)
		}
	}
	demand := func(p actr.Pool) (int, int) { // a window apart
		narrow := p.Models[len(p.Models)-2].Window
		return narrow + 60_000, narrow * 7 / 10
	}
	best := make([]float64, len(names)**tries)
	parallel(*workers, len(best), func(k int) {
		p := simulator.Pools()[names[k / *tries]]
		wide, low := demand(p)
		s := phases(wide, low, random[k%*tries])
		best[k] = simulator.Optimum(&s, p, true, *loss, 1<<20)
	})
	rows := make([][]string, len(names)*len(specs))
	parallel(*workers, len(rows), func(k int) {
		pi, sp := k/len(specs), specs[k%len(specs)]
		if sp.Par.Loss > 0 {
			sp.Par.Loss = *loss
		}
		p := simulator.Pools()[names[pi]]
		wide, low := demand(p)
		serve := func(lens []int, trace func(int, simulator.Step)) (simulator.Session, float64) {
			s := phases(wide, low, lens)
			r := simulator.Run(&s, p, start(sp), opt, trace)
			return s, r.Cost + *loss*float64(r.Forced+r.Unavoidable)
		}
		emit := func(kind string, lens []int) {
			s, cost := serve(lens, nil)
			o := simulator.Optimum(&s, p, true, *loss, 1<<20)
			rows[k] = append(rows[k], fmt.Sprintf("%s,%s,%s,%d,%.5f,%.5f,%.4f,%s", names[pi], sp.Name, kind, len(s.Reqs), cost, o, cost/o, strings.Trim(strings.ReplaceAll(fmt.Sprint(lens), " ", "|"), "[]")))
		}
		lens := []int{1}
		for total := 1; total < 300; {
			n := 300 - total // the low phase lasts until the policy has stepped down
			serve(append(slices.Clone(lens), n), func(i int, st simulator.Step) {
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
			if _, cost := serve(ls, nil); cost/best[pi**tries+i] > worst {
				worst, at = cost/best[pi**tries+i], i
			}
		}
		emit("random-worst", random[at])
	})
	fmt.Println("pool,policy,adversary,requests,cost,optimum,ratio,phases")
	for _, r := range rows {
		for _, l := range r {
			fmt.Println(l)
		}
	}
}
