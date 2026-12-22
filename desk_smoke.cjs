// Offline DOM harness for all workspace rendering branches.
const fs=require('fs'),vm=require('vm'),assert=require('assert')
const src=fs.readFileSync('astronaut_desk.html','utf8').split('<script>')[1].split('</script>')[0].replace(/refresh\(\)\s*$/,'')
const els={},ctx={localStorage:{},window:{memory:['2026-12-21'],scrollTo(){}},document:{getElementById:id=>els[id]??={options:[]},querySelectorAll:()=>[],addEventListener:()=>{},activeElement:{}}}
vm.createContext(ctx)
vm.runInContext(src,ctx)
const quote={price:102},greeks={implied_volatility:23.1,delta:.5,gamma:.03,rho:.01,vega:.1,theta:-.05,asof:'test'}
const call={contract:'US.QQQ261224C100000',ask:1.25,bid:1.1,greeks,estimate:{ev:74,samples:122,cost:1,days:2,breakeven:101.26}}
const daily=Array.from({length:15},(_,i)=>['2026-12-'+(i+1),100,103,99,101+i/10,1000])
for(const live of [false,true]){
 const rows={}
 for(const s of ['SPY','QQQ','IWM','SMH'])rows[s]={daily,close:101,missing:[],...live?{quote,call,bars:daily,forecast:{ewma_sigma_ranges_by_minutes:{5:[101,103]}}}:{history:{answer:'Historical fixture',session:'2026-12-21'}}}
 ctx.data={rows,phase:live?'REGULAR':'CLOSED',portfolio:{status:'Synced',rows:[{code:'TESTPOS',pnl:88}]}}
 vm.runInContext('D=data;R=D.rows',ctx)
 for(let i=0;i<10;i++){
 vm.runInContext('go('+i+')',ctx)
 let h=els.content.innerHTML
 assert(h.includes(vm.runInContext('pages['+i+']',ctx)))
 if(i===3){assert(live?h.includes('74.00')&&h.includes('23.1000'):h.includes('No fresh book'))}
 if(i===6)assert(h.includes('TESTPOS'))
 if(i===8&&!live)assert(h.includes('Historical fixture'))
 }
}
console.log('10 workspaces x 2 session states passed')
