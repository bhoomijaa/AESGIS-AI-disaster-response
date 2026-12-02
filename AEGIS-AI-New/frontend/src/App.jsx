import {useEffect,useRef,useState} from 'react'
import api from './api'
import {Shield, Activity, MapPin, ClipboardList, Boxes, LogOut, AlertTriangle, Plus, RefreshCw, Mic, Square, Search, Sun, Moon, LayoutDashboard, FileText, Warehouse, BarChart3, UserRound, RadioTower} from 'lucide-react'
import {MapContainer,TileLayer,Marker,Popup} from 'react-leaflet'
import {BarChart,Bar,XAxis,YAxis,Tooltip,ResponsiveContainer} from 'recharts'

const demo=[{role:'Manager',email:'manager@aegis.demo',password:'Manager123!',description:'Coordinate incidents and resources.',Icon:ClipboardList},{role:'Citizen',email:'citizen@aegis.demo',password:'Citizen123!',description:'Submit reports and view updates.',Icon:UserRound},{role:'Station',email:'station1@aegis.demo',password:'Station123!',description:'Receive and manage field assignments.',Icon:RadioTower}]
const navIcons={'Overview':LayoutDashboard,'My Reports':FileText,'Reports':ClipboardList,'Submit Report':Plus,'Incidents':AlertTriangle,'Stations & Inventory':Warehouse,'Inventory':Boxes,'Assignments':ClipboardList,'Disaster Map':MapPin,'Analytics':BarChart3}
const RESOURCE_OPTIONS=[['water','litres'],['food','meal rations'],['medical kits','kits'],['rescue equipment','equipment units'],['shelter supplies','person packs'],['helicopters','aircraft'],['rafts','rafts'],['lifeboats','boats'],['life jackets','jackets'],['volunteer teams','teams per shift']]
export default function App(){
 const [user,setUser]=useState(()=>JSON.parse(localStorage.getItem('aegis_user')||'null'))
 const [email,setEmail]=useState('manager@aegis.demo'),[password,setPassword]=useState('Manager123!')
 const [page,setPage]=useState('Overview'),[reports,setReports]=useState([]),[incidents,setIncidents]=useState([]),[stations,setStations]=useState([]),[inventory,setInventory]=useState([]),[analytics,setAnalytics]=useState(null),[map,setMap]=useState({incidents:[],stations:[]}),[notice,setNotice]=useState('')
 const [allocation,setAllocation]=useState(null)
 const [allocationIncident,setAllocationIncident]=useState(null)
 const [demandEditor,setDemandEditor]=useState(null),[demandSaving,setDemandSaving]=useState(false),[demandFeedback,setDemandFeedback]=useState('')
 const [theme,setTheme]=useState(()=>localStorage.getItem('aegis_theme')||'light')
 const [searchQuery,setSearchQuery]=useState('')
 const [selectedDemo,setSelectedDemo]=useState('Manager')
 const [description,setDescription]=useState(''),[lat,setLat]=useState('28.6139'),[lon,setLon]=useState('77.2090'),[image,setImage]=useState(null),[audio,setAudio]=useState(null),[busy,setBusy]=useState(false)
 const [recording,setRecording]=useState(false),[recordingTime,setRecordingTime]=useState(0)
 const recorderRef=useRef(null),chunksRef=useRef([]),recordingTimerRef=useRef(null)
 useEffect(()=>{document.documentElement.dataset.theme=theme;localStorage.setItem('aegis_theme',theme)},[theme])
 useEffect(()=>()=>{if(recordingTimerRef.current)clearInterval(recordingTimerRef.current);const recorder=recorderRef.current;if(recorder?.state==='recording')recorder.stop();recorder?.stream?.getTracks().forEach(track=>track.stop())},[])
 async function startRecording(){
  if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){setNotice('Live recording is not supported in this browser. Upload a saved audio file instead.');return}
  let stream
  try{
   stream=await navigator.mediaDevices.getUserMedia({audio:true})
   const supportedType=['audio/webm;codecs=opus','audio/webm','audio/mp4'].find(type=>MediaRecorder.isTypeSupported(type))
   const recorder=supportedType?new MediaRecorder(stream,{mimeType:supportedType}):new MediaRecorder(stream)
   chunksRef.current=[]
   recorder.ondataavailable=event=>{if(event.data.size)chunksRef.current.push(event.data)}
   recorder.onstop=()=>{
    if(recordingTimerRef.current){clearInterval(recordingTimerRef.current);recordingTimerRef.current=null}
    stream.getTracks().forEach(track=>track.stop())
    const blob=new Blob(chunksRef.current,{type:recorder.mimeType||'audio/webm'})
    if(blob.size){const type=blob.type.startsWith('audio/mp4')?'audio/mp4':'audio/webm';const extension=type==='audio/mp4'?'m4a':'webm';setAudio(new File([blob],`live-recording-${Date.now()}.${extension}`,{type}))}
    setRecording(false);setRecordingTime(0)
   }
   recorder.start();recorderRef.current=recorder;setAudio(null);setRecordingTime(0);setRecording(true)
   recordingTimerRef.current=setInterval(()=>setRecordingTime(seconds=>seconds+1),1000)
   setNotice('Recording started. Stop recording when you have captured the report.')
  }catch(error){stream?.getTracks().forEach(track=>track.stop());setNotice(error.name==='NotAllowedError'?'Microphone access was denied. Allow microphone access or upload a saved recording.':'Could not start live recording. Upload a saved audio file instead.')}
 }
 function stopRecording(){if(recorderRef.current?.state==='recording')recorderRef.current.stop()}
 const recordingClock=`${Math.floor(recordingTime/60).toString().padStart(2,'0')}:${(recordingTime%60).toString().padStart(2,'0')}`
 async function refresh(){
  try{
   const inventoryRequest=user?.role==='citizen'?Promise.resolve({data:[]}):api.get('/inventory')
   const [r,i,s,v,m]=await Promise.all([api.get('/reports'),api.get('/incidents'),api.get('/stations'),inventoryRequest,api.get('/map')])
   setReports(r.data);setIncidents(i.data);setStations(s.data);setInventory(v.data);setMap(m.data)
   if(user?.role==='manager'){const a=await api.get('/analytics');setAnalytics(a.data)}
  }catch(e){setNotice(e.response?.data?.detail||'Could not load dashboard data')}
 }
 useEffect(()=>{if(user)refresh()},[user])
 async function login(e){e.preventDefault();try{const {data}=await api.post('/auth/login',{email,password});localStorage.setItem('aegis_token',data.access_token);localStorage.setItem('aegis_user',JSON.stringify(data.user));setUser(data.user);setNotice('Welcome back.')}catch(e){setNotice(e.response?.data?.detail||'Login failed')}}
 function logout(){localStorage.clear();setUser(null);setNotice('You have signed out.')}
 async function submitReport(e){e.preventDefault();if(recording){setNotice('Stop the live recording before submitting the report.');return}setBusy(true);try{const form=new FormData();form.append('description',description);form.append('latitude',lat);form.append('longitude',lon);if(image)form.append('image',image);if(audio)form.append('audio',audio);const {data}=await api.post('/reports',form);setNotice(`Report #${data.id} submitted. Category: ${data.category}. AI assessment: ${data.assessment_status}.`);setDescription('');await refresh()}catch(e){setNotice(e.response?.data?.detail||'Report submission failed')}finally{setBusy(false)}}
 async function verify(id,status){try{await api.patch(`/reports/${id}/status?status=${status}`);setNotice(`Report ${status}.`);refresh()}catch(e){setNotice('Update failed')}}
 async function retryAssessment(id){try{const {data}=await api.post(`/reports/${id}/reassess`);setNotice(data.assessment_status==='completed'?`AI assessment completed: severity ${data.severity}/10.`:'AI assessment is still unavailable. Check the Gemini service and try again.');await refresh()}catch(e){setNotice(e.response?.data?.detail||'Could not retry the AI assessment')}}
 async function makeIncident(reportsToGroup){const selected=Array.isArray(reportsToGroup)?reportsToGroup:[reportsToGroup];const ids=selected.map(report=>typeof report==='number'?report:report.id);if(!ids.length)return false;const title=ids.length===1?`Incident from report #${ids[0]}`:`Incident from reports ${ids.map(id=>`#${id}`).join(', ')}`;try{await api.post('/incidents',{title,report_ids:ids});setNotice(ids.length===1?'Incident created.':`${ids.length} reports grouped into one incident.`);await refresh();return true}catch(e){setNotice(e.response?.data?.detail||'Could not create incident');return false}}
 async function getRecommendation(incident) {
  const requirements=Object.fromEntries(Object.entries(incident.required_resources||{}).map(([name,need])=>[name,typeof need==='object'?need.quantity:need]))

  try {
    const { data } = await api.post(
      `/incidents/${incident.id}/recommend`,
      requirements
    )

    setAllocation(data)
    setAllocationIncident(incident)
    setNotice("Resource recommendation generated successfully.")
  } catch (error) {
    setNotice(error.response?.data?.detail || "Recommendation failed.")
  }
}

function openDemandEditor(incident){
 const existing=Object.entries(incident.required_resources||{}).map(([resource,need])=>({resource,quantity:typeof need==='object'?need.quantity:need}))
 setDemandFeedback('')
 setDemandEditor({incidentId:incident.id,rows:existing.length?existing:[{resource:'water',quantity:''}]})
}
function updateDemandRow(index,key,value){setDemandEditor(current=>({...current,rows:current.rows.map((row,rowIndex)=>rowIndex===index?{...row,[key]:value}:row)}))}
function addDemandRow(){setDemandEditor(current=>({...current,rows:[...current.rows,{resource:'food',quantity:''}]}))}
function removeDemandRow(index){setDemandEditor(current=>({...current,rows:current.rows.filter((_,rowIndex)=>rowIndex!==index)}))}
async function saveIncidentDemand(){
 if(!demandEditor)return
 const requirements={}
 for(const row of demandEditor.rows){
  const quantity=Number(row.quantity)
  if(!row.quantity)continue
  if(!Number.isSafeInteger(quantity)||quantity<1){setNotice('Enter a positive whole number for each resource quantity.');return}
  requirements[row.resource]=(requirements[row.resource]||0)+quantity
 }
 if(!Object.keys(requirements).length){setNotice('Add at least one confirmed resource quantity.');return}
 setDemandSaving(true)
 setDemandFeedback('')
 try{
  const {data}=await api.put(`/incidents/${demandEditor.incidentId}/demand`,requirements)
  setIncidents(current=>current.map(incident=>incident.id===demandEditor.incidentId?{...incident,required_resources:data.required_resources}:incident))
  setDemandEditor(null);setNotice('Manager-confirmed demand saved. You can now recommend resources.');refresh()
 }catch(error){const message=error.response?.data?.detail||error.message||'Could not save incident demand';setDemandFeedback(message);setNotice(message)}
 finally{setDemandSaving(false)}
}

async function approveAllocation() {
  if (!allocation || !allocationIncident) return

  try {
    await api.post(
      `/incidents/${allocationIncident.id}/approve-allocation`,
      allocation.suggestions
    )

    setNotice("Allocation approved! Inventory reserved successfully.")
    setAllocation(null)
    setAllocationIncident(null)
    await refresh()
  } catch (error) {
    setNotice(error.response?.data?.detail || "Approval failed.")
  }
}
 async function updateAssignment(id,status){try{await api.patch(`/assignments/${id}?status=${status}`);refresh()}catch(e){setNotice('Assignment update failed')}}
 const normalizedQuery=searchQuery.trim().toLowerCase()
 const filteredReports=reports.filter(r=>!normalizedQuery||[r.description,r.category,r.status,String(r.id)].some(v=>String(v||'').toLowerCase().includes(normalizedQuery)))
 const filteredIncidents=incidents.filter(i=>!normalizedQuery||[i.title,i.summary,i.status,String(i.id),...Object.keys(i.required_resources||{})].some(v=>String(v||'').toLowerCase().includes(normalizedQuery)))
 const displayedIncidents=[...filteredIncidents.reduce((bySource,incident)=>{const match=incident.summary==='Manager-created incident grouping'&&incident.title.match(/^Incident from report #(\d+)$/);const key=match?`report-${match[1]}`:`incident-${incident.id}`;if(!bySource.has(key)||incident.id>bySource.get(key).id)bySource.set(key,incident);return bySource},new Map()).values()]
 const collapsedIncidentCount=filteredIncidents.length-displayedIncidents.length
 if(!user)return <div className="login-shell"><div className="portal-topbar"><ThemeToggle theme={theme} onToggle={()=>setTheme(theme==='light'?'dark':'light')}/></div><main className="login-portal"><header className="portal-brand"><div className="portal-emblem"><Shield size={31}/></div><div><p className="portal-kicker">DISASTER RESPONSE NETWORK</p><h1>AEGIS AI</h1><p className="portal-tagline">A coordinated response starts with clear information and dependable public services.</p></div></header><section className="portal-banner"><div><span>AEGIS RESPONSE NETWORK</span><h2>Public safety services</h2></div><Shield size={35}/></section><div className="portal-content"><div className="portal-section-heading"><p className="eyebrow">SECURE OPERATIONS PORTAL</p><h2>Choose your access</h2><p>Select a demo role to fill its sign-in details, or enter your own credentials.</p></div><div className="role-options" role="group" aria-label="Choose demo access role">{demo.map(({role,email:demoEmail,password:demoPassword,description,Icon})=><button type="button" key={role} className={`role-option ${selectedDemo===role?'selected':''}`} aria-pressed={selectedDemo===role} onClick={()=>{setSelectedDemo(role);setEmail(demoEmail);setPassword(demoPassword)}}><span className="role-icon"><Icon size={20}/></span><span className="role-copy"><strong>{role}</strong><small>{description}</small></span><span className="role-radio" aria-hidden="true"/></button>)}</div><form onSubmit={login} className="portal-login-form"><div className="portal-fields"><div><label htmlFor="login-email">Email address</label><input id="login-email" autoComplete="username" value={email} onChange={e=>{setSelectedDemo('');setEmail(e.target.value)}} type="email" required/></div><div><label htmlFor="login-password">Password</label><input id="login-password" autoComplete="current-password" value={password} onChange={e=>{setSelectedDemo('');setPassword(e.target.value)}} type="password" required/></div></div><button className="primary portal-signin">Sign in to AEGIS <span>→</span></button></form>{notice&&<p className="notice" role="alert">{notice}</p>}</div><footer className="portal-footer"><span>AEGIS AI <b>•</b> RESPONSE NETWORK</span><span>Protected access for coordinated response</span></footer></main></div>
 const nav=user.role==='citizen'?['My Reports','Submit Report','Disaster Map']:user.role==='station'?['Assignments','Inventory','Disaster Map']:['Overview','Reports','Incidents','Stations & Inventory','Disaster Map','Analytics']
 return <div className="app-shell"><aside className="sidebar"><Brand/><div className="role-pill"><span className="role-dot"/>{user.role.toUpperCase()} PORTAL</div><nav aria-label="Main navigation">{nav.map(n=>{const Icon=navIcons[n]||Activity;return <button className={page===n?'active':''} onClick={()=>setPage(n)} key={n} aria-label={n} title={n} aria-current={page===n?'page':undefined}><Icon size={18}/><span>{n}</span></button>})}</nav><div className="side-bottom"><div className="online"><i/> System online</div><button onClick={logout}><LogOut size={17}/><span>Sign out</span></button><small className="sidebar-version">AEGIS RESPONSE NETWORK</small></div></aside><main className="main"><header><div className="page-heading"><p className="eyebrow">RESPONSE NETWORK <span>/</span> {user.role.toUpperCase()}</p><h2>{page}</h2></div><div className="header-right">{['Overview','Reports','My Reports','Incidents'].includes(page)&&<label className="global-search"><Search size={17}/><input aria-label={page==='Incidents'?'Search incidents':'Search reports'} value={searchQuery} onChange={e=>setSearchQuery(e.target.value)} placeholder={page==='Incidents'?'Search incidents…':'Search reports…'}/></label>}<ThemeToggle theme={theme} onToggle={()=>setTheme(theme==='light'?'dark':'light')}/><span className="live"><i/> LIVE</span><button className="icon-btn" onClick={refresh} aria-label="Refresh dashboard"><RefreshCw size={17}/></button><div className="avatar" title={user.name}>{user.name?.[0]}</div></div></header>{notice&&<div className="notice-bar" role="status" onClick={()=>setNotice('')}>{notice} <b>×</b></div>}
 {page==='Overview'&&<><div className="welcome"><div><p className="eyebrow">PUBLIC SAFETY DASHBOARD</p><h1>Ready information.<br/><span>Coordinated response.</span></h1><p>Review incoming reports, track active incidents and coordinate the resources each community needs.</p><button className="welcome-action" onClick={()=>setPage(user.role==='citizen'?'Submit Report':'Incidents')}>{user.role==='citizen'?'Submit a report':'Review incidents'} <span>→</span></button></div><div className="welcome-icon"><Shield size={62}/><span>AEGIS / RESPONSE NETWORK</span></div></div><div className="stat-grid">{[['Reports',analytics?.total_reports??reports.length,ClipboardList],['Incidents',analytics?.total_incidents??incidents.length,AlertTriangle],['Active incidents',analytics?.active_incidents??0,Activity],['Response stations',stations.length,MapPin]].map(([label,val,Icon])=><div className="stat-card" key={label}><div><span>{label}</span><Icon size={18}/></div><strong>{val}</strong><small>Current system count</small></div>)}</div><div className="content-grid"><section className="panel"><div className="panel-head"><div><p className="eyebrow">PRIORITY QUEUE</p><h3>Latest reports</h3></div><button className="text-btn" onClick={()=>setPage('Reports')}>View all reports <span>→</span></button></div><ReportTable reports={filteredReports.slice(0,5)} manager={user.role==='manager'} verify={verify} makeIncident={makeIncident} retryAssessment={retryAssessment}/></section><section className="panel map-panel"><div className="panel-head"><div><p className="eyebrow">GEOSPATIAL VIEW</p><h3>Response network</h3></div><button className="text-btn" onClick={()=>setPage('Disaster Map')}>Open map <span>→</span></button></div><MapView data={map}/></section></div></>}
 {page==='Submit Report'&&<section className="panel form-panel"><p className="eyebrow">CITIZEN / INCIDENT INTAKE</p><h3>Report an emergency</h3><p className="muted">Share what happened. Your report is saved even if optional AI services are unavailable.</p><form onSubmit={submitReport} className="report-form"><label>What happened?</label><textarea required minLength="8" value={description} onChange={e=>setDescription(e.target.value)} placeholder="Describe the emergency, people affected and immediate needs..."/><div className="two-col"><div><label>Latitude</label><input value={lat} onChange={e=>setLat(e.target.value)}/></div><div><label>Longitude</label><input value={lon} onChange={e=>setLon(e.target.value)}/></div></div><div className="two-col"><div><label>Evidence image (optional)</label><input type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>setImage(e.target.files[0])}/></div><div><label>Saved audio recording (optional)</label><input type="file" accept="audio/*" onChange={e=>setAudio(e.target.files[0])}/><div style={{marginTop:12}}><label>Record live audio</label><div style={{display:'flex',alignItems:'center',gap:10,flexWrap:'wrap'}}><button type="button" className={recording?'mini danger':'secondary'} onClick={recording?stopRecording:startRecording} disabled={busy}>{recording?<><Square size={14}/> Stop recording</>:<><Mic size={14}/> Start recording</>}</button>{recording&&<span style={{color:'#f28b82',fontSize:12,fontVariantNumeric:'tabular-nums'}}>● Recording {recordingClock}</span>}</div>{audio&&<small className="muted" style={{display:'block',marginTop:8}}>Audio ready: {audio.name}</small>}</div></div></div><button className="primary" disabled={busy||recording}>{busy?'Processing report...':recording?'Stop recording to submit':'Submit report →'}</button></form></section>}
 {(page==='My Reports'||page==='Reports')&&<section className="panel"><div className="panel-head"><div><p className="eyebrow">INTAKE MANAGEMENT</p><h3>{page==='My Reports'?'Your submissions':'All citizen reports'}</h3></div>{user.role==='citizen'&&<button className="primary" onClick={()=>setPage('Submit Report')}>+ New report</button>}</div><ReportTable reports={filteredReports} manager={user.role==='manager'} verify={verify} makeIncident={makeIncident} retryAssessment={retryAssessment}/></section>}
 
{page === 'Incidents' && (
  <>
    {collapsedIncidentCount>0&&<div className="notice-bar" role="status">Showing one current incident group per report; {collapsedIncidentCount} repeated group{collapsedIncidentCount===1?'':'s'} collapsed.</div>}
    <div className="card-grid">
      {displayedIncidents.map(i => (
        <div className="panel incident-card" key={i.id}>
          <div className="severity">
            SEVERITY {i.severity}/10
          </div>
          <h3>{i.title}</h3>
          <p>{i.summary}</p>
          {(i.estimated_affected!=null||i.estimated_injured!=null||i.estimated_displaced!=null||i.estimated_missing!=null)&&<div className="impact-grid">
            {[['Affected',i.estimated_affected],['Injured',i.estimated_injured],['Displaced',i.estimated_displaced],['Missing',i.estimated_missing]].map(([label,value])=><div className="impact-stat" key={label}><strong>{value==null?'—':`~${value}`}</strong><small>{label}</small></div>)}
          </div>}
          {Object.keys(i.required_resources||{}).length>0&&<div className="resource-needs"><b>Estimated response needs</b><ul>{Object.entries(i.required_resources).map(([resource,need])=><li key={resource}><span>{resource}</span><strong>{typeof need==='object'?`${need.quantity} ${need.unit}`:need}</strong></li>)}</ul><details><summary>Quantity assumptions</summary><ul>{Object.entries(i.required_resources).map(([resource,need])=><li key={resource}>{typeof need==='object'?need.basis:'Synthetic estimate; unit basis not recorded'}</li>)}</ul></details></div>}
          {i.is_synthetic&&<small style={{display:'block',color:'#e5b76a',margin:'10px 0'}}>Synthetic planning estimates — verify before response decisions.</small>}
          {demandEditor?.incidentId===i.id&&<form className="demand-editor" onSubmit={event=>{event.preventDefault();saveIncidentDemand()}}>
            <b>Confirm resource demand</b>
            <p>Citizens can describe what happened. As manager, enter quantities confirmed by the field team. Recommendations will be limited by these quantities and available stock.</p>
            {demandFeedback&&<div className="demand-error" role="alert">Could not save demand: {demandFeedback}</div>}
            {demandEditor.rows.map((row,index)=><div className="demand-row" key={`${i.id}-${index}`}>
              <label><span>Resource</span><select value={row.resource} onChange={event=>updateDemandRow(index,'resource',event.target.value)}>{RESOURCE_OPTIONS.map(([name,unit])=><option key={name} value={name}>{name} ({unit})</option>)}</select></label>
              <label><span>Confirmed quantity</span><input type="number" min="1" step="1" required value={row.quantity} onChange={event=>updateDemandRow(index,'quantity',event.target.value)} placeholder="e.g. 20"/></label>
              <button type="button" className="mini danger" aria-label="Remove resource" onClick={()=>removeDemandRow(index)} disabled={demandEditor.rows.length===1}>Remove</button>
            </div>)}
            <div className="demand-actions"><button type="button" className="secondary" onClick={addDemandRow}>+ Add resource</button><button type="submit" className="primary" disabled={demandSaving}>{demandSaving?'Saving…':'Save confirmed demand'}</button><button type="button" className="secondary" onClick={()=>setDemandEditor(null)}>Cancel</button></div>
          </form>}
          <small>
            INCIDENT #{i.id} · {i.status.toUpperCase()}
          </small>

          {demandEditor?.incidentId!==i.id&&<div className="incident-actions">
            {Object.keys(i.required_resources||{}).length>0?<><button className="primary" onClick={()=>getRecommendation(i)}>Recommend resources</button><button className="secondary" onClick={()=>openDemandEditor(i)}>Edit demand</button></>:<button className="primary" onClick={()=>openDemandEditor(i)}>Set confirmed demand</button>}
          </div>}
        </div>
      ))}
    </div>

    {allocation && (
      <section className="panel">
        <div className="panel-head">
          <div>
            <p className="eyebrow">RESOURCE ALLOCATION</p>
            <h3>Review recommendation</h3>
            <p className="muted">
              {allocationIncident?.title}
            </p>
          </div>
          <span className="status verified">READY FOR REVIEW</span>
        </div>

        {allocation.demand&&<div className="notice">Demand used: {Object.entries(allocation.demand).map(([resource,need])=>`${resource} ${typeof need==='object'?`${need.quantity} ${need.unit}`:need}`).join(' · ')}</div>}

        {allocation.bankers&&<div className="notice" style={{marginTop:12}}><b>Banker safety check:</b> {allocation.bankers.withheld_resources?.length?`Withheld reusable requests for ${allocation.bankers.withheld_resources.join(', ')} because they would leave the system unsafe. `:'Safe allocation state. '}{allocation.bankers.safe_sequence?.length?<>Safe sequence: {allocation.bankers.safe_sequence.join(' → ')}.</>:null}<small style={{display:'block',marginTop:5}}>This check covers reusable equipment and volunteer teams by shift. Consumables such as water and food are capped by saved demand and available stock.</small></div>}

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>STATION</th>
                <th>RESOURCE</th>
                <th>QUANTITY</th>
                <th>DISTANCE (KM)</th>
              </tr>
            </thead>
            <tbody>
              {allocation.suggestions.map((s, index) => (
                <tr key={index}>
                  <td>{s.station}</td>
                  <td>{s.resource}</td>
                  <td>{s.quantity}</td>
                  <td>{s.distance_km}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <h3 style={{marginTop: 22}}>Unfulfilled demand</h3>

        {Object.keys(allocation.unmet).length === 0 ? (
          <p className="muted">All resource requirements can be fulfilled.</p>
        ) : (
          Object.entries(allocation.unmet).map(([resource, quantity]) => (
            <p key={resource}>
              {resource}: {quantity} units unmet
            </p>
          ))
        )}

        <div style={{display:'flex', gap:12, marginTop:20}}>
          <button
            className="primary"
            onClick={approveAllocation}
          >
            Approve allocation
          </button>

          <button
            className="secondary"
            onClick={() => {
              setAllocation(null)
              setAllocationIncident(null)
              setNotice("Recommendation rejected.")
            }}
          >
            Reject
          </button>
        </div>
      </section>
    )}
  </>
)}

 {page==='Stations & Inventory'&&<section className="panel"><div className="panel-head"><div><p className="eyebrow">RESOURCE READINESS</p><h3>Station inventory</h3></div></div><InventoryTable rows={inventory}/></section>}
 {page==='Inventory'&&<section className="panel"><p className="eyebrow">STATION STOCK</p><h3>Authorized inventory</h3><InventoryTable rows={inventory}/></section>}
 {page==='Assignments'&&<Assignments update={updateAssignment}/>}
 {page==='Disaster Map'&&<section className="panel"><p className="eyebrow">LIVE GEOSPATIAL INTELLIGENCE</p><h3>Incidents & response stations</h3><MapView data={map} large/></section>}
 {page==='Analytics'&&<div className="content-grid"><section className="panel"><p className="eyebrow">INCIDENT DISTRIBUTION</p><h3>Reports by category</h3><div className="chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={analytics?.categories||[]} layout="vertical"><XAxis type="number"/><YAxis dataKey="category" type="category" width={170} tick={{fontSize:10}}/><Tooltip/><Bar dataKey="count" fill="#35b8a1" radius={[0,4,4,0]}/></BarChart></ResponsiveContainer></div></section><section className="panel"><p className="eyebrow">SEVERITY PROFILE</p><h3>Incidents by severity</h3><div className="chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={analytics?.severity||[]}><XAxis dataKey="severity"/><YAxis allowDecimals={false}/><Tooltip/><Bar dataKey="count" fill="#f0a34a" radius={[4,4,0,0]}/></BarChart></ResponsiveContainer></div></section></div>}
 </main></div>
}
function ReportTable({reports,manager,verify,makeIncident,retryAssessment}){
 const [selectedIds,setSelectedIds]=useState([])
 const selectable=reports.filter(report=>!report.incident_id)
 const visibleKey=selectable.map(report=>report.id).join(',')
 useEffect(()=>{const visible=new Set(visibleKey?visibleKey.split(',').map(Number):[]);setSelectedIds(current=>current.filter(id=>visible.has(id)))},[visibleKey])
 const visibleSelected=selectedIds.filter(id=>selectable.some(report=>report.id===id))
 function toggleSelected(id,checked){setSelectedIds(current=>checked?[...new Set([...current,id])]:current.filter(selected=>selected!==id))}
 async function groupSelected(){if(await makeIncident(visibleSelected))setSelectedIds([])}
 return <div className="report-table-shell">
  {manager&&visibleSelected.length>0&&<div className="report-table-toolbar"><span>{visibleSelected.length} report{visibleSelected.length===1?'':'s'} selected</span><button className="primary" onClick={groupSelected}>Group selected into one incident</button><button className="secondary" onClick={()=>setSelectedIds([])}>Clear selection</button></div>}
  <div className="table-wrap"><table><thead><tr>{manager&&<th>GROUP</th>}<th>REPORT</th><th>CATEGORY</th><th>SEVERITY</th><th>STATUS</th>{manager&&<th>ACTION</th>}</tr></thead><tbody>{reports.map(r=><tr key={r.id}>{manager&&<td>{!r.incident_id&&<input type="checkbox" aria-label={`Select report ${r.id} for grouping`} checked={selectedIds.includes(r.id)} onChange={event=>toggleSelected(r.id,event.target.checked)}/>}</td>}<td><b>#{r.id}</b><small className="report-description">{r.description}</small>{r.summary&&<small className="report-ai-summary" title={r.summary}><b>Summary:</b> {r.summary}</small>}{!r.summary&&r.transcription&&<small className="report-ai-summary" title={r.transcription}><b>Transcript preview:</b> {r.transcription}</small>}{r.transcription&&<details className="report-transcript"><summary>View full voice transcript</summary><p>{r.transcription}</p></details>}</td><td>{r.category?.replaceAll('_',' ')}</td><td>{r.severity?`${r.severity}/10`:r.assessment_status==='unavailable'?'Unavailable':'Pending'}</td><td><span className={`status ${r.status}`}>{r.status}</span></td>{manager&&<td className="report-actions">{r.assessment_status==='unavailable'&&<button className="mini" onClick={()=>retryAssessment(r.id)}>Retry AI</button>}<button className="mini" onClick={()=>verify(r.id,'verified')}>Verify</button> <button className="mini danger" onClick={()=>verify(r.id,'rejected')}>Reject</button> {r.incident_id?<button className="mini" disabled title={`Already grouped as incident #${r.incident_id}`}>Grouped #{r.incident_id}</button>:<button className="mini" onClick={()=>makeIncident(r)}>Group</button>}</td>}</tr>)}</tbody></table>{!reports.length&&<div className="empty">No reports yet.</div>}</div>
 </div>
}
function InventoryTable({rows}){return <div className="table-wrap"><table><thead><tr><th>STATION</th><th>RESOURCE</th><th>ALLOCATION TYPE</th><th>IN STOCK</th><th>RESERVED</th><th>AVAILABLE</th></tr></thead><tbody>{rows.map(r=><tr key={r.id}><td>{r.station}</td><td>{r.resource}{r.unit&&<small>{r.unit}</small>}</td><td><span className={`allocation-type ${r.allocation_mode||'consumable'}`}>{r.allocation_mode||'consumable'}</span></td><td>{r.quantity}</td><td>{r.reserved}</td><td><b>{r.available}</b></td></tr>)}</tbody></table></div>}
function Brand(){return <div className="side-brand"><div className="brand-mark"><Shield size={23}/></div><div><b>AEGIS <span>AI</span></b><small>RESPONSE NETWORK</small></div></div>}
function ThemeToggle({theme,onToggle}){const Icon=theme==='light'?Moon:Sun;const label=theme==='light'?'Dark mode':'Bright mode';return <button className="theme-toggle" type="button" onClick={onToggle} aria-label={`Switch to ${label.toLowerCase()}`} title={`Switch to ${label.toLowerCase()}`}><Icon size={16}/><span>{label}</span></button>}
function Assignments({update}){const [rows,setRows]=useState([]);useEffect(()=>{api.get('/assignments').then(r=>setRows(r.data))},[]);return <section className="panel"><p className="eyebrow">FIELD OPERATIONS</p><h3>Station assignments</h3><div className="table-wrap"><table><thead><tr><th>RESOURCE</th><th>QUANTITY</th><th>STATUS</th><th>UPDATE</th></tr></thead><tbody>{rows.map(r=><tr><td>{r.resource}</td><td>{r.quantity}</td><td>{r.status}</td><td><select onChange={e=>update(r.id,e.target.value)} defaultValue=""><option value="" disabled>Choose</option>{['accepted','rejected','dispatched','fulfilled'].map(s=><option>{s}</option>)}</select></td></tr>)}</tbody></table></div></section>}
function MapView({data,large}){return <div className={`map ${large?'map-large':''}`}><MapContainer center={[28.6139,77.2090]} zoom={10} scrollWheelZoom={true} style={{height:'100%',width:'100%'}}><TileLayer attribution='&copy; OpenStreetMap' url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"/>{(data.incidents||[]).map(i=><Marker key={'i'+i.id} position={[i.latitude,i.longitude]}><Popup><b>{i.title}</b><br/>Severity {i.severity}/10</Popup></Marker>)}{(data.stations||[]).map(s=><Marker key={'s'+s.id} position={[s.latitude,s.longitude]}><Popup><b>{s.name}</b><br/>Response station</Popup></Marker>)}</MapContainer></div>}
