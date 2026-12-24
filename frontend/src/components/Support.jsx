import React, {useEffect, useState} from 'react'
import {request} from '../api'

const send = (path, data={}, method='POST') => request(path,{method,body:JSON.stringify(data)})
const row = 'flex flex-wrap items-center justify-between gap-3 border-b border-black/10 py-3 last:border-0'
const panel = 'panel p-5 space-y-3'
const time = value => new Date(value).toLocaleString('en-IN',{dateStyle:'medium',timeStyle:'short'})
function useTask(){
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  async function run(fn){
    if(busy) return
    setError('')
    setBusy(true)
    try { await fn() } catch(e){ setError(e.message) } finally {setBusy(false)}
  }
  return {busy,run,notice:error?<p className="text-red-600" role="alert">{error}</p>:busy?<p role="status">Working…</p>:null}
}

export function Mentors(){
  const [data,setData]=useState(null)
  const {busy,run,notice}=useTask()
  const load=async()=>setData(await request('/support/assignments'))
  useEffect(()=>{run(load)},[])
  return <div className="max-w-3xl space-y-4 text-sm">
    <h1 className="text-2xl font-semibold">Mentor assignments</h1>
    <p className="text-muted">Choose an active faculty member from the student’s section. Changing mentors removes the previous mentor’s access and cancels their future bookings with this student.</p>
    {notice}
    <div className={panel}>{data?.students.map(s=><div className={row} key={s.id}>
      <div><strong>{s.name}</strong><p className="text-muted">{s.id} · Section {s.section}</p></div>
      <select className="field max-w-xs" aria-label={'Mentor for '+s.name} disabled={busy} value={s.mentor_id||''}
        onChange={e=>{const id=e.target.value
          if(s.mentor_id && !window.confirm('Change mentor and cancel future bookings for '+s.name+'?')) return
          run(async()=>{await send('/support/assignments/'+s.id,{mentor_id:id||null},'PUT'); await load()})
        }}>
        <option value="">Unassigned</option>
        {data.faculty.filter(f=>f.section===s.section).map(f=><option key={f.id} value={f.id}>{f.full_name}</option>)}
      </select>
    </div>)}</div>
  </div>
}

function Reviews({sid,onRefresh}){
  const [records,setRecords]=useState([])
  const [q,setQ]=useState('')
  const [progress,setProgress]=useState({})
  const {busy,run,notice}=useTask()
  const load=async()=>setRecords((await request('/support/history/'+sid+'?q='+encodeURIComponent(q))).records)
  useEffect(()=>{run(load)},[])
  function review(id,save){
    run(async()=>{
      const url='/support/plans/'+id
      const data=save?await send(url+'/review'):await request(url)
      setProgress(prev=>({...prev,[id]:data}))
      if(save){await load(); onRefresh()}
    })
  }
  return <div className="space-y-3">
    <form className="flex gap-2" onSubmit={e=>{e.preventDefault();run(load)}}>
      <input className="field flex-1 min-w-0" value={q} onChange={e=>setQ(e.target.value)} placeholder="Search summaries and mentor notes" aria-label="Find prior plans"/>
      <button className="btn-secondary" disabled={busy}>Search</button>
    </form>
    {notice}
    {!busy&&!records.length&&<p className="text-muted">No matching plans. Draft a plan in Students and approve it in Student support.</p>}
    {records.map(r=><article key={r.id} className="space-y-3 border-t border-black/10 py-4">
      <p className="text-muted">{r.id} · {time(r.created_at)} · {r.status}</p>
      <p>{r.summary}</p>
      {r.faculty_notes&&<p className="panel-subtle p-3 whitespace-pre-wrap">Mentor note · {r.faculty_notes}</p>}
      <div className="flex flex-wrap gap-2">
        <button className="btn-secondary" disabled={busy} onClick={()=>review(r.id,false)}>Review history</button>
        {r.status==='In Progress'&&<button className="btn-primary" disabled={busy} onClick={()=>review(r.id,true)}>Record progress & update plan</button>}
      </div>
      {r.status==='In Progress'&&<p className="text-xs text-muted">Next review {r.follow_up_date}. Updating saves current attendance and marks and shares revised actions with the student.</p>}
      {progress[r.id]&&<div className="panel-subtle p-4 space-y-3">
        <p>Starting attendance {progress[r.id].baseline.attendance}% · Marks {progress[r.id].baseline.marks}%</p>
        {progress[r.id].reviews.map(x=><div key={x.id}><strong>{time(x.recorded)} · {x.attendance}% attendance · {x.marks}% marks</strong><p>{x.recommendation}</p></div>)}
      </div>}
    </article>)}
  </div>
}

export function Support({faculty=false,students=[],onRefresh}){
  const [data,setData]=useState(null)
  const [start,setStart]=useState('')
  const [sid,setSid]=useState('')
  const {busy,run,notice}=useTask()
  const path='/support/meetings'
  const load=async()=>setData(await request(path))
  useEffect(()=>{run(load)},[])
  const mentees=students.filter(s=>s.risk_score!=null)
  const selected=mentees.find(s=>s.id===sid)||mentees[0]
  return <div className="max-w-3xl space-y-5 text-sm leading-relaxed">
    <h1 className="text-2xl font-semibold">{faculty?'Mentoring':'My mentor'}</h1>
    {data?.actions.map((p,i)=><section key={i} className={panel}>
      <h2 className="font-semibold text-base">Your next steps · Review {p.follow_up}</h2>
      <ul className="list-disc pl-5 space-y-2">{p.steps.map((s,j)=><li key={j}>{s}</li>)}</ul>
    </section>)}
    <section className={panel}>
      <h2 className="font-semibold text-base">{faculty?'Meeting availability':data?.mentor||'Mentor meetings'}</h2>
      <p className="text-muted">30 minutes · Times shown in your local time. Bookings stay in AcadOS. No invitations are sent.</p>
      {faculty&&selected&&<form className="flex flex-wrap gap-3" onSubmit={e=>{e.preventDefault();run(async()=>{await send(path,{start:new Date(start).toISOString()}); setStart('');await load()})}}>
        <input className="field max-w-xs" required type="datetime-local" aria-label="Meeting start" value={start} onChange={e=>setStart(e.target.value)}/>
        <button className="btn-primary" disabled={busy}>Offer time</button>
      </form>}
      {notice}
      {data&&(!data.mentor||faculty&&!selected)?<p>Ask your administrator to assign a mentor.</p>:data&&!data.slots.length&&<p>No upcoming times available.</p>}
      {data?.slots.map(s=>{
        const cancel=faculty||!!s.student_id
        return <div key={s.id} className={row}><div><strong>{time(s.start*1000)}</strong>
          <p>{s.student_id?(faculty?s.name:'Booked'):'Available'}</p></div>
          <button disabled={busy} className={cancel?'btn-secondary':'btn-primary'} onClick={()=>{
            if(cancel&&!window.confirm('Cancel this '+(s.student_id?'booking':'time slot')+'?')) return
            run(async()=>{await send(path+'/'+s.id+(cancel?'/cancel':'/book'));await load()})
          }}>{cancel?'Cancel':'Book meeting'}</button></div>
      })}
      <button className="btn-ghost" disabled={busy} onClick={()=>run(load)}>Refresh times</button>
    </section>
    {faculty&&selected&&<section className={panel}>
      <h2 className="font-semibold text-base">Plan reviews</h2>
      <select className="field" value={selected.id} aria-label="Mentee" onChange={e=>setSid(e.target.value)}>
        {mentees.map(s=><option key={s.id} value={s.id}>{s.name} · {s.id}</option>)}
      </select>
      <Reviews key={selected.id} sid={selected.id} onRefresh={onRefresh}/>
    </section>}
  </div>
}

export function Practice(){
  const [data,setData]=useState(null)
  const [source,setSource]=useState('')
  const [query,setQuery]=useState('')
  const [matches,setMatches]=useState(null)
  const [quiz,setQuiz]=useState(null)
  const [answers,setAnswers]=useState([])
  const [result,setResult]=useState(null)
  const {busy,run,notice}=useTask()
  const load=async()=>setData(await request('/learning/sources'))
  useEffect(()=>{run(load)},[])
  const key=source||data?.sources[0]?.id
  function reset(){setQuiz(null);setResult(null);setMatches(null)}
  return <div className="max-w-3xl space-y-5 text-sm leading-relaxed">
    <h1 className="text-2xl font-semibold">Practice</h1>
    <section className={panel}>
      <h2 className="font-semibold text-base">Study from your course documents</h2>
      {data&&!key&&<p>No course documents published yet.</p>}
      {key&&<><select disabled={busy} value={key} className="field" aria-label="Course source" onChange={e=>{reset();setSource(e.target.value)}}>
        {data.sources.map(s=><option key={s.id} value={s.id}>{s.is_demo?'Demo · ':''}{s.title}</option>)}</select>
        <input disabled={busy} className="field w-full" maxLength={200} placeholder="Optional topic, e.g. SQL" aria-label="Topic" value={query} onChange={e=>{reset();setQuery(e.target.value)}}/>
        <div className="flex flex-wrap gap-2">
          <button className="btn-secondary" disabled={busy} onClick={()=>run(async()=>{reset();setMatches((await request('/learning/sources/'+key+'?q='+encodeURIComponent(query))).matches)})}>Read passages</button>
          <button className="btn-primary" disabled={busy} onClick={()=>run(async()=>{reset();const x=await send('/learning/quiz',{source:key,query});setQuiz(x);setAnswers(x.questions.map(()=>''))})}>Create practice quiz</button>
        </div></>}
      {notice}
      {matches?.length===0&&<p>No matching passage.</p>}
      {matches?.map(m=><div key={m.chunk_index}><strong>Passage {m.chunk_index}</strong><p className="whitespace-pre-wrap">{m.content}</p></div>)}
    </section>
    {quiz&&<form className={panel} onSubmit={e=>{e.preventDefault();run(async()=>{setResult(await send('/learning/quiz/'+quiz.id,{answers}));await load()})}}>
      <h2 className="font-semibold text-base">{result?'Score '+result.score+' / '+answers.length:'Fill each gap with one word from the document'}</h2>
      {quiz.questions.map((q,i)=><div key={i} className="space-y-2">
        <label className="block">{i+1}. {q}<input required className="field mt-2 block" disabled={busy||!!result} value={answers[i]} onChange={e=>setAnswers(answers.map((a,j)=>j===i?e.target.value:a))}/></label>
        {result&&<div className="panel-subtle p-3"><strong>{result.feedback[i].correct?'Correct':'Answer · '+result.feedback[i].answer}</strong><p>{result.feedback[i].citation.content}</p><p className="text-muted">{result.feedback[i].citation.source} · Passage {result.feedback[i].citation.chunk_index}</p></div>}
      </div>)}
      {!result&&<button className="btn-primary" disabled={busy}>Check answers</button>}
    </form>}
    {!!data?.attempts.length&&<section className={panel}><h2 className="font-semibold text-base">Recent practice</h2>
      {data.attempts.map((a,i)=><div className={row} key={i}><div>{a.source}<p className="text-muted">{time(a.created)}</p></div><strong>{a.score} / {a.total}</strong></div>)}</section>}
  </div>
}
