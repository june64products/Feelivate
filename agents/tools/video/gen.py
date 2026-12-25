"""Generate one audience film's four parts from a config:
   <n>-io.html (intro/outro from aud-template.html), <n>-flow.html (flow.html re-personaed),
   <n>-report.html (report-clean.html with the week's data), <n>_vo.json (voice lines on the shared anchors).
   python gen.py skills founders habits exam
"""
import json, sys, re

FLOW = open('flow.html', encoding='utf-8').read()
REPORT = open('report-clean.html', encoding='utf-8').read()
TEMPLATE = open('aud-template.html', encoding='utf-8').read()

# the strings in flow.html that carry the persona
ORIG = dict(
 PROMPT="const PROMPT=\"I want to learn Python so I can work in AI and become irreplaceable in the job market. I'm a complete beginner. I've tried 3–4 times before and never stayed consistent — I forget things because I never revise. I can give 2 hours every day.\";",
 Q1='["What exactly do you want to achieve?","Write real Python programs and start on AI basics"],',
 Q2='["How much time can you give, and when?","2 hours a day, every day"],',
 Q3='["Where are you now, and what usually gets in the way?","Complete beginner. I start strong and stop by day 3"],',
 Q4='["Why does this actually matter to you? The real reason.","A good job. I want to be irreplaceable."],',
 TWEAK='const TWEAK="I have college during the day — can we keep everything in the evenings?";',
 PLAN_A="""const PLAN_A=[
  "Morning — Install Python + VS Code. Write five tiny programs: print, variables, input.",
  "Morning — if/else and loops: build a number-guessing game.",
  "Morning — Lists and dicts: a to-do list in the terminal.",
  "Morning — Functions: break the game into small functions.",
  "Morning — Files: save the to-do list and load it back.",
  "Morning — Mini project: an expense tracker.",
  "Morning — Run every program once. Then rest.",
];""",
 PLAN_B="""const PLAN_B=[
  "Evening, 7 pm — Install Python + VS Code. Write five tiny programs: print, variables, input.",
  "Evening, 7 pm — 10-min revision of Mon. Then if/else and loops: a number-guessing game.",
  "Evening, 7 pm — 10-min revision. Lists and dicts: a to-do list in the terminal.",
  "Evening, 7 pm — 10-min revision. Functions: break the game into small functions.",
  "Evening, 7 pm — 10-min revision. Files: save the to-do list and load it back.",
  "Evening, 7 pm — 10-min revision. Mini project: an expense tracker.",
  "Evening, 7 pm — 30-min revision of the week. Run every program once. Then rest.",
];""",
 TODAY="""const TODAY_TASKS=[
  "Install Python + VS Code. Write five tiny programs: print, variables, input.",
  "10-min revision. Then if/else and loops: a number-guessing game.",
  "10-min revision. Lists and dicts: a to-do list in the terminal.",
  "10-min revision. Functions: break the game into small functions.",
  "10-min revision. Files: save the to-do list and load it back.",
  "10-min revision. Mini project: an expense tracker.",
  "30-min revision of the week. Run every program once.",
];""",
 PILL="mk(pill,'sat','Learn Python',",
 MENTOR="\"Here's your Week 1 — small programs every evening, because you said you forget what you don't use. If it looks right, hit Let's go — or tell me what to change.\"",
 THEME="const planTheme=mk(planHead,'clash','Python, from zero',",
 THEME2="planTheme.textContent=swapped?'Python, from zero — in the evenings':'Python, from zero';",
 SAVED="<b style=\"color:#F59E0B\">motivated (8/10)</b> — Focused and curious. The first five programs felt doable.",
)

def js_arr(name, items):
    return f"const {name}=[\n" + "".join(f"  {json.dumps(x, ensure_ascii=False)},\n" for x in items) + "];"

def make_flow(f):
    s = FLOW
    rep = [
        (ORIG['PROMPT'], f"const PROMPT={json.dumps(f['prompt'], ensure_ascii=False)};"),
        (ORIG['Q1'], f'["What exactly do you want to achieve?",{json.dumps(f["qa"][0], ensure_ascii=False)}],'),
        (ORIG['Q2'], f'["How much time can you give, and when?",{json.dumps(f["qa"][1], ensure_ascii=False)}],'),
        (ORIG['Q3'], f'["Where are you now, and what usually gets in the way?",{json.dumps(f["qa"][2], ensure_ascii=False)}],'),
        (ORIG['Q4'], f'["Why does this actually matter to you? The real reason.",{json.dumps(f["qa"][3], ensure_ascii=False)}],'),
        (ORIG['TWEAK'], f"const TWEAK={json.dumps(f['tweak'], ensure_ascii=False)};"),
        (ORIG['PLAN_A'], js_arr('PLAN_A', f['plan_a'])),
        (ORIG['PLAN_B'], js_arr('PLAN_B', f['plan_b'])),
        (ORIG['TODAY'], js_arr('TODAY_TASKS', f['today'])),
        (ORIG['PILL'], f"mk(pill,'sat',{json.dumps(f['pill'])},"),
        (ORIG['MENTOR'], json.dumps(f['mentor'], ensure_ascii=False)),
        (ORIG['THEME'], f"const planTheme=mk(planHead,'clash',{json.dumps(f['theme'], ensure_ascii=False)},"),
        (ORIG['THEME2'], f"planTheme.textContent=swapped?{json.dumps(f['theme2'], ensure_ascii=False)}:{json.dumps(f['theme'], ensure_ascii=False)};"),
        (ORIG['SAVED'], f['saved']),
    ]
    for a, b in rep:
        assert s.count(a) == 1, ('flow', a[:60], s.count(a))
        s = s.replace(a, b)
    return s

def make_report(r):
    s = REPORT
    i = s.index('const DAYS=['); j = s.index('];', i) + 2
    days_js = "const DAYS=[\n" + "".join(
        " {w:%s,n:%d,task:%s,emo:%s,s:%s,q:%s,ck:%s},\n" % (
            json.dumps(d['w']), d['n'], json.dumps(d['task'], ensure_ascii=False),
            json.dumps(d['emo']) if d['emo'] else 'null', d['s'] if d['s'] is not None else 'null',
            json.dumps(d['q'], ensure_ascii=False) if d['q'] else 'null', json.dumps(d['ck'])) for d in r['days']) + "];"
    s = s[:i] + days_js + s[j:]
    done = sum(1 for d in r['days'] if d['ck'] == 'done'); missed = 7 - done
    scores = [d['s'] for d in r['days'] if d['s'] is not None]
    avg = round(sum(scores) / len(scores), 1); cons = round(done / 7 * 100)
    mom = round(0.4 * cons + 0.3 * avg * 10 + 0.3 * cons)
    rep = [
        ("'Week 3 · 3 Aug – 9 Aug · Put a rhythm under it'", repr(r['meta']), 1),
        ("5 of 7 days. Monday was the high point.", r['headline'], 1),
        ('<span class="chip a" id="g1c1"><i class="dot" style="background:#6b7280"></i>mostly proud</span>',
         f'<span class="chip a" id="g1c1"><i class="dot" style="background:{r["chip1"][0]}"></i>{r["chip1"][1]}</span>', 1),
        ('<span class="chip a" id="g1c2"><i class="dot" style="background:#f59e0b"></i>best day Mon</span>',
         f'<span class="chip a" id="g1c2"><i class="dot" style="background:{r["chip2"][0]}"></i>{r["chip2"][1]}</span>', 1),
        ("Badge: 71% consistency at a 6.8/10 average mood.", f"Badge: {cons}% consistency at a {avg}/10 average mood.", 1),
        ("const m=70*eo(", f"const m={mom}*eo(", 1),
        ("${cell('Consistency','71','%','<span class=\"dn\">▼ 15% vs last week</span>')}", f"${{cell('Consistency','{cons}','%','{done} of 7 days')}}", 1),
        ("${cell('Days done','5','/7','<span class=\"dn\">▼ 1 vs last week</span>')}", f"${{cell('Days done','{done}','/7','{missed} missed')}}", 1),
        ("${cell('Avg mood','6.8','/10','<span class=\"up\">▲ 0.1 vs last week</span>')}", f"${{cell('Avg mood','{avg}','/10','{len(scores)} evening notes')}}", 1),
        ("${cell('Momentum','70','','<span class=\"dn\">▼ 10 vs last week</span>')}", "${cell('vs last week','—','','from Week 2')}", 1),
        ("best Mon · Sun", r['best'], 2),
        ("  const mix=['motivated','frustrated','focused','content','proud'];",
         "  const mixC=(()=>{const c={};DAYS.forEach(d=>{if(d.emo)c[d.emo]=(c[d.emo]||0)+1});const tot=Object.values(c).reduce((a,b)=>a+b,0);return Object.entries(c).sort((a,b)=>b[1]-a[1]).map(([m,n])=>[m,Math.round(n/tot*100)])})();\n  const mix=mixC.map(x=>x[0]);", 1),
        ("${mix.map(m=>`<i class=\"mx a\" style=\"display:block;height:100%;width:20%;background:${ec(m)};transform-origin:0 50%\"></i>`).join('')}",
         "${mixC.map(([m,pc])=>`<i class=\"mx a\" style=\"display:block;height:100%;width:${pc}%;background:${ec(m)};transform-origin:0 50%\"></i>`).join('')}", 1),
        ("${mix.map(m=>`<span style=\"display:inline-flex;align-items:center;gap:5px\"><i class=\"dot\" style=\"background:${ec(m)}\"></i>${m} 20%</span>`).join('')}",
         "${mixC.map(([m,pc])=>`<span style=\"display:inline-flex;align-items:center;gap:5px\"><i class=\"dot\" style=\"background:${ec(m)}\"></i>${m} ${pc}%</span>`).join('')}", 1),
        ('<stop offset="0" stop-color="#f59e0b" stop-opacity="0.32"/><stop offset="1" stop-color="#f59e0b" stop-opacity="0"/>',
         f'<stop offset="0" stop-color="{r["grad"]}" stop-opacity="0.32"/><stop offset="1" stop-color="{r["grad"]}" stop-opacity="0"/>', 1),
        ("const words='Rhythm makes it sound like a real instrument.'", f"const words={json.dumps(r['quote'], ensure_ascii=False)}", 1),
        ("['Wins','var(--color-success)','5 of 7 days logged, averaging 6.8/10 on mood.'],['Dips','var(--accent-warm)','2 day(s) went unlogged.'],",
         f"['Wins','var(--color-success)',{json.dumps(r['wins'], ensure_ascii=False)}],['Dips','var(--accent-warm)',{json.dumps(r['dips'], ensure_ascii=False)}],", 1),
        ("['Pattern','#6366f1','Mood tracked with the difficulty of the week’s focus — put a rhythm under it.']", f"['Pattern','#6366f1',{json.dumps(r['pattern'], ensure_ascii=False)}]", 1),
        ("In your words · Monday · motivated 8/10", r['quote_cap'], 1),
        ("Keep showing up every day.", r['next'], 1),
        ("Plan Week 4 →", "Plan Week 2 →", 1),
        ("  ev(T0+0.1,'cardin',{vel:0.8}); ev(T0+0.62,'ding',{vel:0.6,note:0});\n  return p=>{\n    headAnim(rep,p); fadeUp(n1,p-0.08,{dur:0.35,dy:12,bl:6});",
         "  ev(T0+0.1,'cardin',{vel:0.8}); ev(T0+0.62,'ding',{vel:0.6,note:0}); ev(T0+1.5,'tap',{vel:0.8}); ev(T0+1.54,'thock',{vel:0.9});\n  const finger=mk(rep.closest('.shot'),null,null,{left:'0px',top:'0px',width:'90px',height:'90px',borderRadius:'50%',background:'rgba(255,255,255,.18)',border:'2px solid rgba(255,255,255,.5)',opacity:0});\n  return p=>{\n    headAnim(rep,p); fadeUp(n1,p-0.08,{dur:0.35,dy:12,bl:6});", 1),
        ("    fadeUp(h,p-0.3,{dur:0.3,dy:8,bl:4}); pop(b,p-0.6,{dur:0.45,from:0.7,dy:6});\n  };",
         "    fadeUp(h,p-0.3,{dur:0.3,dy:8,bl:4}); pop(b,p-0.6,{dur:0.45,from:0.7,dy:6});\n    const tq=p-1.5; const br=b.getBoundingClientRect();\n    tf(finger,{o:tq>-0.4&&tq<0.5?clamp((tq+0.4)/0.2)*(1-clamp((tq-0.15)/0.3)):0,s:tq<0?1.3:lerp(1.3,0.8,clamp(tq/0.12)),x:br.left+br.width/2-45,y:br.top+br.height/2-45});\n    if(tq>=0)b.style.transform+=` scale(${1-pulse(clamp(tq/0.25))*0.08})`;\n  };", 1),
    ]
    for a, b, exp in rep:
        assert s.count(a) == exp, ('report', a[:60], s.count(a), exp)
        s = s.replace(a, b)
    return s, dict(done=done, avg=avg, cons=cons, mom=mom)

ANCHORS = [0.30, 2.45, 5.25, 8.30, 11.40, 13.00, 17.30, 21.00, 23.30, 25.10, 27.60, 29.50, 33.20, 35.20, 38.90, 42.30, 44.70, 47.00, 49.70]

def D(w, n, task, emo, s, q, ck): return dict(w=w, n=n, task=task, emo=emo, s=s, q=q, ck=ck)

CFGS = {}

CFGS['skills'] = dict(
 io=dict(hook=dict(l1="Two years.", l2="on the wall.", kick="guitar · camera · sketchbook · spanish · keyboard"),
  pain=dict(c1="Bought it. Started it.", c2="Never kept it.", title="Things I started", right="since 2024",
   rows=[["GTR","Acoustic guitar — knows four chords","2 years","pct"],["CAM","Camera — still on auto mode","1 year",""],["ES","Spanish app — streak: 0","lesson 3","due"],
         ["SK","Sketchbook — page 5 of 120","paused",""],["PNO","Keyboard — still in the box","someday","due"],["BK","Reading — 2 of 12 books","march","pct"]],
   note="talent was never the problem"),
  know=dict(l1="You don’t need talent.", l2="You need", l3="twenty minutes, tonight.", size3=88, okDays=2),
  tileSub="one goal · twenty minutes a night · one honest partner",
  week2=dict(lab="Week 2 · Learn guitar", t1="Week 2, built from Week 1.", t2="Two new shapes, G and D. Fifteen minutes stays. Thursday moves earlier — you said evenings slip.",
   rows=[["Mon · 8 pm","15 min: learn G. Slow, clean."],["Wed · 7 pm","15 min: G and Em, switching."],["Sat · 11 am","20 min: all four chords, in time."]],
   cer="Built from what actually happened in Week 1.<br>Day 8 is tomorrow.", streak=5),
  back=dict(big="Two years.", l2="Then one week.", l3="Then a song."), cta="Start tonight."),
 flow=dict(prompt="I've had a guitar on my wall for two years and never learned it. I keep starting and quitting after a week. I can give 20 minutes every evening, nothing more.",
  qa=["Play one full song, start to finish","20 minutes, every evening","Zero chords. I quit after the first week, every time","Two years of walking past it. I want that to stop."],
  tweak="My fingers are going to hurt at first — can we keep the sessions short?",
  plan_a=["Evening — tune the guitar, then learn Em and Am. 30 min.","Evening — Em, Am and G. 30 min of chord changes.","Evening — add D. 30 min: all four shapes in a row.","Evening — strumming patterns over the four chords. 30 min.","Evening — first song: the verse, slowly. 30 min.","Evening — the chorus. 30 min.","Evening — play the whole song once. Then rest."],
  plan_b=["Evening — tune the guitar with an app, then just hold it for 10 min. Get used to the weight.","Evening — 10 min finger stretches on the fretboard, no chords yet. Build the callus habit.","Evening — learn Em. One finger shape, 15 min. Press until it rings clean.","Evening — Em again, 15 min. Strum it slowly, listen for buzzing strings.","Evening — learn Am. 15 min. Compare the shape to Em — they are neighbours.","Rest day — let the fingertips recover. Soreness now is normal.","Evening — 15 min: alternate Em and Am slowly. No rhythm yet, just the shapes."],
  today=["Tune the guitar with an app, then just hold it for 10 min. Get used to the weight.","10 min finger stretches on the fretboard, no chords yet. Build the callus habit.","Learn Em. One finger shape, 15 min. Press until it rings clean.","Em again, 15 min. Strum it slowly, listen for buzzing strings.","Learn Am. 15 min. Compare the shape to Em — they are neighbours.","Rest day — let the fingertips recover. Soreness now is normal.","15 min: alternate Em and Am slowly. No rhythm yet, just the shapes."],
  pill="Learn guitar", mentor="Here's your Week 1 — short evening sessions, because you said you quit after the first week. If it looks right, hit Let's go — or tell me what to change.",
  theme="Make friends with the instrument", theme2="Make friends with the instrument — short sessions",
  saved='<b style="color:#F59E0B">motivated (8/10)</b> — Finally took it off the wall after two years.'),
 report=dict(days=[
   D('Mon',20,'Evening — tune the guitar with an app, then just hold it for 10 min. Get used to the weight.','motivated',8,'Finally took it off the wall after two years.','done'),
   D('Tue',21,'Evening — 10 min finger stretches on the fretboard, no chords yet. Build the callus habit.','motivated',7,'Fingers hurt but in a good way.','done'),
   D('Wed',22,'Evening — learn Em. One finger shape, 15 min. Press until it rings clean.','focused',7,'Em is buzzing but it’s a chord.','done'),
   D('Thu',23,'Evening — Em again, 15 min. Strum it slowly, listen for buzzing strings.',None,None,None,'missed'),
   D('Fri',24,'Evening — learn Am. 15 min. Compare the shape to Em — they are neighbours.','proud',8,'Two chords in and it still feels possible.','done'),
   D('Sat',25,'Rest day — let the fingertips recover. Soreness now is normal.',None,None,None,'skipped'),
   D('Sun',26,'Evening — 15 min: alternate Em and Am slowly. No rhythm yet, just the shapes.','focused',7,'Slow changes, but changes.','done')],
  meta="Week 1 · 20 Jul – 26 Jul · Make friends with the instrument", headline="5 of 7 days. Monday was the high point.",
  chip1=["#f59e0b","mostly motivated"], chip2=["#f59e0b","best day Mon"], best="best Mon · Fri", grad="#f59e0b",
  quote="Finally took it off the wall after two years.", quote_cap="In your words · Monday · motivated 8/10",
  wins="5 of 7 days logged, averaging 7.4/10 on mood. Two chords in one week.", dips="Two days went unlogged: Thursday, and the rest day.",
  pattern="Mood tracked with the difficulty of the week’s focus — make friends with the instrument.", next="Add G and D. Keep every session at fifteen minutes."),
 vo=["The guitar on the wall. Two years.","You bought it. You started. You never kept it.","Talent was never the problem.","You need twenty minutes tonight. And someone who asks.","Feelivate changes that.",
     "Write your goal. The real one.","Four questions. Answer honestly.","Your week. Too long? Say so.","Fifteen minutes. Fine.","It rebuilds it around you. Then you lock it.","One session a night. Done.",
     "Each night, a sixty-second voice note. Even on sore days.","Keep showing up.","On Sunday, your real report. What you played, what you skipped.","Your words, read back. Hear yourself.",
     "One button. Next week adds two chords.","Week after week, it gets better.","Two years. Then one week. Then a song.","Feelivate. Free. Start tonight."])

CFGS['founders'] = dict(
 io=dict(hook=dict(l1="Ship it", l2="this week.", l3="— week eleven.", kick="landing page · pricing · demo · launch post"),
  pain=dict(c1="Clients get deadlines.", c2="Your thing gets “someday”.", title="Launch checklist", right="since march",
   rows=[["LP","Landing page — 80% done","since mar","pct"],["$","Pricing page — “later”","later","due"],["DEMO","60-second demo — never recorded","someday","due"],
         ["LI","Launch post — draft #7","unposted",""],["MAIL","Cold emails to past clients","0 sent","due"],["WL","Waitlist — 14 people, no update","3 months",""]],
   note="invoices went out on time, though"),
  know=dict(l1="You can ship for others.", l2="For yourself,", l3="there’s no Friday.", size1=84, okDays=1),
  tileSub="one launch · thirty minutes a morning · one honest partner",
  week2=dict(lab="Week 2 · Launch the store", t1="Week 2, built from Week 1.", t2="Thirty-minute mornings stay. The big build splits in two — client days ate it. Checkout ships by Saturday noon.",
   rows=[["Mon · 7 am","30 min: reply to the four people who answered."],["Wed · 7 am","30 min: pricing page live. Three tiers."],["Sat · 9 am","2 hours: checkout, ship v1 by noon."]],
   cer="Built around the client week you actually have.<br>Day 8 is tomorrow, 7 am.", streak=5),
  back=dict(big="Ship it", l2="this week.", l3="Actually."), cta="Start this week."),
 flow=dict(prompt="I'm a freelance designer and I want to launch my own template store, but client work eats every day. 'Launch next month' has been on my list since March. I can give one hour each morning before client calls.",
  qa=["Launch v1 with three templates and get the first ten paying customers","One hour, 7 to 8 am, before client work","Landing page 80% done since March. Every launch task loses to a client deadline","I build other people's businesses. I want one that's mine."],
  tweak="Mornings get eaten too. Can weekdays be 30-minute shipping tasks, with one big block on Saturday?",
  plan_a=["7 am — Finish the landing page copy. 60 min.","7 am — Pricing page, three tiers. 60 min.","7 am — Record a 60-second demo on your phone. 60 min.","7 am — Build the checkout. 60 min.","7 am — Write and post the launch post. 60 min.","Rest day.","10 am — Send 10 emails to past clients. 60 min."],
  plan_b=["7 am — 30 min: landing page headline + first section. Ship it live, ugly is fine.","7 am — 30 min: pricing page, three tiers, no FAQ.","7 am — 30 min: record the 60-second demo on your phone. One take.","7 am — 30 min: send 5 emails to past clients, demo attached.","7 am — 30 min: post the demo on LinkedIn. Reply to every comment tonight.","9 am — 2 hours: build the checkout and ship v1.","Rest day — write down what broke. That's Week 2."],
  today=["30 min: landing page headline + first section. Ship it live, ugly is fine.","30 min: pricing page, three tiers, no FAQ.","30 min: record the 60-second demo on your phone. One take.","30 min: send 5 emails to past clients, demo attached.","30 min: post the demo on LinkedIn. Reply to every comment tonight.","2 hours: build the checkout and ship v1.","Rest day — write down what broke. That's Week 2."],
  pill="Launch the store", mentor="Here's your Week 1 — thirty-minute shipping tasks before client work and one build block on Saturday, because you said launch tasks always lose to client deadlines. If it looks right, hit Let's go — or tell me what to change.",
  theme="Launch, in 30-minute pieces", theme2="Launch, in 30-minute pieces — Saturday build",
  saved='<b style="color:#F59E0B">motivated (8/10)</b> — Shipped the ugly landing page. It’s live.'),
 report=dict(days=[
   D('Mon',15,'7 am — 30 min: landing page headline + first section. Ship it live, ugly is fine.','motivated',8,'Shipped the ugly landing page. It’s live.','done'),
   D('Tue',16,'7 am — 30 min: pricing page, three tiers, no FAQ.','focused',7,'Three tiers. Took twenty-five minutes.','done'),
   D('Wed',17,'7 am — 30 min: record the 60-second demo on your phone. One take.','proud',8,'One take. It exists now.','done'),
   D('Thu',18,'7 am — 30 min: send 5 emails to past clients, demo attached.',None,None,None,'missed'),
   D('Fri',19,'7 am — 30 min: post the demo on LinkedIn. Reply to every comment tonight.','motivated',8,'Posted it. Four people replied.','done'),
   D('Sat',20,'9 am — 2 hours: build the checkout and ship v1.','drained',6,'Checkout half done. Ran out at noon.','done'),
   D('Sun',21,'Rest day — write down what broke. That’s Week 2.',None,None,None,'skipped')],
  meta="Week 1 · 15 Dec – 21 Dec · Launch, in 30-minute pieces", headline="5 of 7 days. Monday was the high point.",
  chip1=["#f59e0b","mostly motivated"], chip2=["#f59e0b","best day Mon"], best="best Mon · Wed", grad="#f59e0b",
  quote="Posted it. Four people replied.", quote_cap="In your words · Friday · motivated 8/10",
  wins="5 of 7 days logged, averaging 7.4/10 on mood. The landing page, the pricing page and the demo exist now.", dips="Thursday went unlogged — a client launch. Saturday’s build ran out of time.",
  pattern="Thirty-minute mornings shipped every time. The two-hour block was the one that slipped.", next="Keep the 30-minute mornings. Split Saturday’s build in two."),
 vo=["Ship it this week. You’ve said that for eleven weeks.","Clients get deadlines. Your own thing gets someday.","Invoices went out on time, though.","You can ship for others. For yourself, there’s no Friday.","Feelivate changes that.",
     "Write your goal. The real one.","Four questions. Answer honestly.","Your week. Too much? Say so.","Thirty minutes a morning. Fine.","It rebuilds around your client days. Then you lock it.","One shipping task a day. Done.",
     "Each night, a sixty-second voice note. Even on client days.","Keep showing up.","On Sunday, your real report. What shipped, what slipped.","Your words, read back. See the pattern.",
     "One button. Next week fits your client week.","Week after week, it gets better.","Ship it this week. Actually.","Feelivate. Free. Start this week."])

CFGS['habits'] = dict(
 io=dict(hook=dict(l1="5:00 alarm.", l2="5:09 snooze.", l3="7:40 — tomorrow.", kick="monday · tuesday · wednesday · new week, new me"),
  pain=dict(c1="Five habits at once", c2="is five things to quit.", title="The new routine", right="week 1",
   rows=[["5AM","Wake at 5","mon ✓ tue ✓ wed —","pct"],["H2O","Water + 10-min stretch","mon ✓ tue ✓ wed —","pct"],["BOOK","Read 20 minutes","mon ✓ tue — wed —","due"],
         ["RUN","3 km run","mon ✓ tue — wed —","due"],["NOPH","No phone till 8","mon — tue — wed —","due"],["JRNL","Journal, three lines","mon ✓ tue — wed —","due"]],
   note="wednesday, the alarm won"),
  know=dict(l1="You don’t need a new you.", l2="You need", l3="two habits that hold.", size1=84, size3=88, okDays=2),
  tileSub="two habits · one locked week · one honest partner",
  week2=dict(lab="Week 2 · Morning routine", t1="Week 2, built from Week 1.", t2="The walk and the water held all week. Reading joins now — ten minutes, after the walk. Nothing else is added.",
   rows=[["Mon · 6:30","Wake, water, 10-min walk. Then 10 min reading."],["Thu · 6:30","Same. Phone stays in the kitchen till 7:30."],["Sun · 8:00","Sleep in. Walk whenever. Note how the week felt."]],
   cer="Two habits held. The third is earned.<br>Day 8 is tomorrow, 6:30.", streak=6),
  back=dict(big="5:00 alarm.", l2="Make it 6:30.", l3="Make it stick."), cta="Start tomorrow morning."),
 flow=dict(prompt="I want a morning routine that actually sticks: wake at 6, a short walk, some reading, no phone for the first hour. I've tried five-habit mornings three times and quit by Wednesday every time.",
  qa=["A morning I can keep for a month, not a perfect one","6:30 to 7:30, before work","I do everything on Monday and nothing by Thursday","I start every day already behind. I want one calm hour."],
  tweak="Can we start with only two habits and add the rest later? Five at once is how I quit.",
  plan_a=["6:00 — Wake. Water, 10-min stretch, 3 km run, 20 min reading, no phone till 8.","6:00 — Same: water, stretch, run, read, no phone.","6:00 — Same routine. Add three lines of journal.","6:00 — Same routine.","6:00 — Same routine.","Rest.","6:00 — Same routine, lighter run."],
  plan_b=["6:30 — Wake. Glass of water, 10-minute walk. That's the whole task.","6:30 — Water, 10-minute walk. Same route.","6:30 — Water, 10-minute walk. Phone stays in the kitchen till 7:30.","6:30 — Water, 10-minute walk.","6:30 — Water, 10-minute walk. Notice what you want to add. Don't add it.","Rest day — sleep in. Walk whenever you like.","7:30 — Water, walk. Tonight, tell your partner which habit comes next."],
  today=["Wake. Glass of water, 10-minute walk. That's the whole task.","Water, 10-minute walk. Same route.","Water, 10-minute walk. Phone stays in the kitchen till 7:30.","Water, 10-minute walk.","Water, 10-minute walk. Notice what you want to add. Don't add it.","Rest day — sleep in. Walk whenever you like.","Water, walk. Tonight, tell your partner which habit comes next."],
  pill="Morning routine", mentor="Here's your Week 1 — two habits only, water and a ten-minute walk, because you said five at once is how you quit. If it looks right, hit Let's go — or tell me what to change.",
  theme="Two habits, every morning", theme2="Two habits, every morning — nothing else",
  saved='<b style="color:#0EA5E9">calm (8/10)</b> — Ten minutes. That’s it. Weirdly proud.'),
 report=dict(days=[
   D('Mon',15,'6:30 — Wake. Glass of water, 10-minute walk. That’s the whole task.','calm',8,'Ten minutes. That’s it. Weirdly proud.','done'),
   D('Tue',16,'6:30 — Water, 10-minute walk. Same route.','calm',7,'Walked in the rain. Kept it anyway.','done'),
   D('Wed',17,'6:30 — Water, 10-minute walk. Phone stays in the kitchen till 7:30.','focused',7,'Phone in the kitchen. Read the news at 7:40, not 6:31.','done'),
   D('Thu',18,'6:30 — Water, 10-minute walk.',None,None,None,'missed'),
   D('Fri',19,'6:30 — Water, 10-minute walk. Notice what you want to add. Don’t add it.','calm',8,'Wanted to add running. Didn’t. Walked.','done'),
   D('Sat',20,'Rest day — sleep in. Walk whenever you like.',None,None,None,'skipped'),
   D('Sun',21,'7:30 — Water, walk. Tonight, tell your partner which habit comes next.','calm',7,'Slept in. Still walked.','done')],
  meta="Week 1 · 15 Dec – 21 Dec · Two habits, every morning", headline="5 of 7 days. Monday was the high point.",
  chip1=["#0ea5e9","mostly calm"], chip2=["#0ea5e9","best day Mon"], best="best Mon · Fri", grad="#0ea5e9",
  quote="Walked in the rain. Kept it anyway.", quote_cap="In your words · Tuesday · calm 7/10",
  wins="5 of 7 days logged, averaging 7.4/10 on mood. Two habits, four mornings in a row.", dips="Thursday went unlogged — a late night. Saturday was rest.",
  pattern="The mornings held because there were two things, not five. By Friday you wanted to add more — that urge is the old pattern.", next="Add ten minutes of reading after the walk. Nothing else."),
 vo=["Five a.m. alarm. Five-oh-nine, snooze. Tomorrow.","New week, new routine. Five habits at once.","Monday it works. Wednesday the alarm wins.","You don’t need a new you. You need two habits that hold.","Feelivate changes that.",
     "Write your goal. The real one.","Four questions. Answer honestly.","Your week. Too much? Say so.","Two habits. Fine.","It rebuilds it around you. Then you lock it.","One small morning. Done.",
     "Each night, a sixty-second voice note. Even on bad days.","Keep showing up.","On Sunday, your real report. What held, what slipped.","Your words, read back. See the pattern.",
     "One button. Next week adds one thing. Only one.","Week after week, it gets better.","Five a.m. alarm. Make it six thirty. Make it stick.","Feelivate. Free. Start tomorrow morning."])

CFGS['exam'] = dict(
 io=dict(hook=dict(l1="61 days.", l2="14 units.", l3="Unit 1, again.", kick="gate · cat · upsc · semester · boards"),
  pain=dict(c1="Reading isn’t revising.", c2="And nobody tests you.", title="Syllabus tracker", right="61 days left",
   rows=[["U1","Unit 1 — read three times","done ×3","pct"],["U2","Unit 2 — notes made, never revised","read",""],["U3","Unit 3 — half, then a break","half","pct"],
         ["U4","Units 4 to 9 — not started","0%","due"],["U10","Units 10 to 14 — “last month”","0%","due"],["PYQ","Previous year papers attempted","0 / 10","due"]],
   note="the plan restarts every monday"),
  know=dict(l1="You know the syllabus.", l2="You just never", l3="test yourself.", okDays=2),
  tileSub="one exam · one locked week · one honest partner",
  week2=dict(lab="Week 2 · GATE in 54 days", t1="Week 2, built from Week 1.", t2="The Saturday test stays — it was the best hour of the week. Ten PYQs now open every evening, before any reading. Units 4 and 5 this week.",
   rows=[["Mon · 6 pm","10 PYQs first. Then Unit 4: notes, 90 min."],["Thu · 6 pm","10 PYQs. Unit 5. Revise Unit 3 for 20 min."],["Sat · 10 am","Timed test: 25 questions, Units 1–5."]],
   cer="Built from the test score, not the mood.<br>Day 8 is tomorrow, 6 pm.", streak=5),
  back=dict(big="61 days.", l2="One week at a time.", l3="Tested."), cta="Start tonight."),
 flow=dict(prompt="I'm preparing for GATE. 61 days left, 14 units. I keep re-reading Unit 1 and never test myself. I can give 3 hours every evening.",
  qa=["Cover all 14 units once, with tests, before the exam","3 hours, 6 to 9 pm, every day","Unit 1 three times, Unit 3 half. Zero mock tests","This is my second attempt. I'm not doing a third."],
  tweak="Add a 20-question test every Saturday — I never test myself, and reading feels like progress.",
  plan_a=["6 pm — Unit 3, second half: notes. 3 hours.","6 pm — Unit 4: notes.","6 pm — Unit 4: finish, then revise Unit 3.","6 pm — Unit 5: notes.","6 pm — Unit 5: finish.","Revision of Units 3 to 5.","Rest."],
  plan_b=["6 pm — Unit 3, second half: notes, then 15 PYQs on it. 3 hours.","6 pm — Unit 4: notes. 15 PYQs.","6 pm — Unit 4: finish. 20 min revising Unit 3 first.","6 pm — Unit 5: notes. 15 PYQs.","6 pm — Unit 5: finish. 20 min revising Unit 4 first.","10 am — Timed test: 20 questions from Units 3–5, 90 minutes. Then fix every wrong answer.","Rest day — one 30-min pass through the week's mistakes."],
  today=["Unit 3, second half: notes, then 15 PYQs on it.","Unit 4: notes. 15 PYQs.","Unit 4: finish. 20 min revising Unit 3 first.","Unit 5: notes. 15 PYQs.","Unit 5: finish. 20 min revising Unit 4 first.","Timed test: 20 questions from Units 3–5, 90 minutes. Then fix every wrong answer.","Rest day — one 30-min pass through the week's mistakes."],
  pill="GATE in 61 days", mentor="Here's your Week 1 — one unit at a time with questions attached, and a timed test on Saturday, because you said reading feels like progress but isn't. If it looks right, hit Let's go — or tell me what to change.",
  theme="Units 3 to 5, tested", theme2="Units 3 to 5, tested — Saturday mock",
  saved='<b style="color:#6366F1">focused (7/10)</b> — Fifteen questions. Got nine. Finally know what I don’t know.'),
 report=dict(days=[
   D('Mon',15,'6 pm — Unit 3, second half: notes, then 15 PYQs on it. 3 hours.','focused',7,'Fifteen questions. Got nine. Finally know what I don’t know.','done'),
   D('Tue',16,'6 pm — Unit 4: notes. 15 PYQs.','focused',6,'Unit 4 is heavy. Did the questions anyway.','done'),
   D('Wed',17,'6 pm — Unit 4: finish. 20 min revising Unit 3 first.','frustrated',6,'Revised Unit 3 — remembered half.','done'),
   D('Thu',18,'6 pm — Unit 5: notes. 15 PYQs.',None,None,None,'missed'),
   D('Fri',19,'6 pm — Unit 5: finish. 20 min revising Unit 4 first.','focused',7,'Unit 5 done. Two days early.','done'),
   D('Sat',20,'10 am — Timed test: 20 questions from Units 3–5, 90 minutes. Then fix every wrong answer.','proud',8,'Mock: 11 of 20. Reading never told me that.','done'),
   D('Sun',21,'Rest day — one 30-min pass through the week’s mistakes.',None,None,None,'skipped')],
  meta="Week 1 · 15 Dec – 21 Dec · Units 3 to 5, tested", headline="5 of 7 days. Saturday was the high point.",
  chip1=["#6366f1","mostly focused"], chip2=["#6b7280","best day Sat"], best="best Sat · Mon", grad="#6366f1",
  quote="Mock: 11 of 20. Reading never told me that.", quote_cap="In your words · Saturday · proud 8/10",
  wins="5 of 7 days logged, averaging 6.8/10 on mood. Three units covered with questions, and your first timed test.", dips="Thursday went unlogged — a college assignment. Sunday’s mistake pass too.",
  pattern="Your mood was highest on test days and lowest on pure reading days. The test told you more than the notes did.", next="Open every evening with 10 PYQs. Keep the Saturday test."),
 vo=["Sixty-one days. Fourteen units.","Unit one, for the third time.","Reading isn’t revising. And nobody tests you.","You know the syllabus. You just never test yourself.","Feelivate changes that.",
     "Write your goal. The real one.","Four questions. Answer honestly.","Your week. Not right? Say so.","Add a Saturday test.","It rebuilds the week around it. Then you lock it.","One unit a night. Done.",
     "Each night, a sixty-second voice note. Even on bad days.","Keep showing up.","On Sunday, your real report. Your score, not your feeling.","Your words, read back. See the pattern.",
     "One button. Next week is planned from the score.","Week after week, it gets better.","Sixty-one days. One week at a time. Tested.","Feelivate. Free. Start tonight."])

def apply_brief(path):
    """A planner brief: {"base": "<audience>", "name": ..., "overrides": {"io.hook": {...}, "flow.prompt": "...", "vo_open": [...]}}.
    Returns (name, cfg) with the overrides applied to a deep copy of the base config."""
    import copy
    b = json.load(open(path, encoding='utf-8'))
    base = b.get('base')
    if base not in CFGS:
        raise SystemExit(f"base {base!r} has no generated config here; bases available: {sorted(CFGS)}. "
                         "students/pro/fitness films are hand-made (make_stu.sh / make_pro.sh / make_fit.sh): edit their html by hand.")
    c = copy.deepcopy(CFGS[base])
    ov = b.get('overrides') or {}
    if ov.get('io.hook'):
        c['io']['hook'] = {**c['io']['hook'], **{k: v for k, v in ov['io.hook'].items() if v}}
    if ov.get('flow.prompt'):
        c['flow']['prompt'] = ov['flow.prompt']
    if ov.get('vo_open'):
        lines = [str(x) for x in ov['vo_open'] if x][:5]
        c['vo'] = lines + c['vo'][len(lines):]
    name = re.sub(r'[^a-z0-9]+', '-', str(b.get('name') or f"{base}-brief").lower()).strip('-')[:40] or base
    CFGS[name] = c
    return name

args = sys.argv[1:]
if args[:1] == ['--cfg']:
    args = [apply_brief(args[1])] + args[2:]

for name in args:
    c = CFGS[name]
    open(f'{name}-io.html', 'w', encoding='utf-8').write(TEMPLATE.replace('__CFG__', json.dumps(c['io'], ensure_ascii=False)))
    open(f'{name}-flow.html', 'w', encoding='utf-8').write(make_flow(c['flow']))
    html, stats = make_report(c['report'])
    open(f'{name}-report.html', 'w', encoding='utf-8').write(html)
    assert len(c['vo']) == len(ANCHORS), (name, len(c['vo']))
    vo = dict(name=name, dur=52.0, voice="JBFqnCBsd6RMkjVDRZzb", model="eleven_multilingual_v2",
              settings={"stability": 0.35, "similarity_boost": 0.8, "style": 0.5, "use_speaker_boost": True},
              duck_db=9, min_gap=0.2, vo_gain=0.95, lines=[[a, t] for a, t in zip(ANCHORS, c['vo'])])
    json.dump(vo, open(f'{name}_vo.json', 'w'), indent=1, ensure_ascii=False)
    print(name, 'ok', stats)
