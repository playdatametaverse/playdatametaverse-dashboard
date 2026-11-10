const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');

test('API account form resumes the same failed job and clears it only after completion',async()=>{
  class Element{
    constructor(tag='div'){this.tagName=tag.toUpperCase();this.children=[];this.dataset={};this.value='';this.hidden=false;this.textContent='';}
    append(...nodes){this.children.push(...nodes);}
    replaceChildren(...nodes){this.children=nodes;}
    get options(){return this.children;}
    addEventListener(){} querySelectorAll(){return [];} querySelector(){return new Element();}
    showModal(){this.open=true;} close(){this.open=false;}
  }
  const elements=new Map(),storage=new Map(),posts=[];
  const get=id=>{if(!elements.has(id))elements.set(id,new Element());return elements.get(id)};
  get('accountCount').value='2';get('accountNames').value='LOCAL NAME ONE\nLOCAL NAME TWO';
  get('cohort').value='mlo-1';get('accountCohort').value='mlo-1';get('accountNumber').value='1';
  get('accountCohort').append(Object.assign(new Element('option'),{value:'mlo-1'}));
  const key='11111111-1111-4111-8111-111111111111';let poll=0;
  const sandbox={document:{getElementById:get,createElement:tag=>new Element(tag),body:{dataset:{readOnly:'true'}}},
    window:{addEventListener(){},dispatchEvent(){}},CustomEvent:class{},
    crypto:{randomUUID:()=>key},Option:class extends Element{constructor(text,value){super('option');this.textContent=text;this.value=value;}},
    localStorage:{getItem:k=>storage.get(k)||null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)},
    setTimeout:()=>1,clearTimeout(){},location:{assign(){throw Error('Unexpected logout')}},
    fetch:async(url,options={})=>{
      let body;
      if(url==='/api/account-jobs/pending/')body={request_id:null};
      else if(url==='/api/cohorts/')body={cohorts:[{code:'mlo-1',name:'MLO 1기'}]};
      else if(url==='/api/account-jobs/'){posts.push(JSON.parse(options.body));body={request_id:key};}
      else if(url===`/api/account-jobs/${key}/`){poll++;body={request_id:key,cohort:'mlo-1',total:2,prepared:1,recent:[],phase:poll===1?'failed':'completed',resumable:poll===1,message:'connection lost',result:{cohort:'mlo-1',cohort_label:'MLO 1기',count:2,accounts:[]}};}
      else throw Error(url);
      return {ok:true,status:200,json:async()=>body};
    }};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../../static/account-management.js'),'utf8'),sandbox);
  const flush=()=>new Promise(resolve=>setImmediate(resolve));await flush();
  await get('openAccounts').onclick();
  assert.equal(get('accountCohort').options.some(option=>option.value==='new'),false);
  await get('accountForm').onsubmit({preventDefault(){}});await flush();
  assert.equal(posts[0].request_id,key);assert.equal(posts[0].count,2);
  assert.equal(storage.get('dashboard-account-job-v1'),key);
  assert.equal(get('createAccounts').textContent,'중단한 생성 이어하기');
  await get('accountForm').onsubmit({preventDefault(){}});await flush();
  assert.deepEqual(posts[1],{request_id:key});
  assert.equal(storage.has('dashboard-account-job-v1'),false);
  assert.equal(get('accountResult').hidden,false);
});
