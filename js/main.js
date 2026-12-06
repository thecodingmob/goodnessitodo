/* contact form: sends the message to the backend */
var API_URL='/api/contact'; /* if the backend lives on another domain, use its full URL, e.g. 'https://yourname.pythonanywhere.com/api/contact' */

var form=document.getElementById('form');
var statusEl=document.getElementById('status');
var sendBtn=form.querySelector('button[type="submit"]');

function showStatus(msg,isError){
  statusEl.textContent=msg;
  statusEl.className=isError?'err':'';
}

form.addEventListener('submit',function(e){
  e.preventDefault();
  sendBtn.disabled=true;
  showStatus('Sending...',false);

  var payload={
    name:document.getElementById('name').value,
    email:document.getElementById('email').value,
    message:document.getElementById('message').value,
    website:document.getElementById('website').value /* hidden spam trap, must stay empty */
  };

  fetch(API_URL,{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify(payload)
  })
  .then(function(res){
    return res.json().catch(function(){return {}}).then(function(data){return {res:res,data:data}});
  })
  .then(function(r){
    if(r.res.ok&&r.data.ok){
      form.reset();
      showStatus('Thanks! Your message has been sent. I’ll reply soon.',false);
    }else{
      var msg=r.data.error;
      if(!msg&&r.data.errors){msg=Object.values(r.data.errors)[0]}
      showStatus(msg||'Something went wrong. Please try again.',true);
    }
  })
  .catch(function(){
    showStatus('Could not reach the server. Check your connection and try again.',true);
  })
  .then(function(){sendBtn.disabled=false});
});

/* project modal: edit the text below for each project */
var projects={
  brandme:{
    color:'var(--pink)',tag:'Agency site',title:'BrandME',
    text:['A done-for-you web design and development service for small businesses and SMEs. Clients get a professional website delivered in 7 days or less, without having to handle any of the technical work.',
          'Each site is fast, mobile-friendly, and built around practical features like WhatsApp-connected quote forms and Meta and TikTok pixel integration.'],
    tools:['HTML','CSS','JavaScript','WhatsApp forms','Meta Pixel','TikTok Pixel'],link:'https://brandme.com.ng'
  },
  edurocks:{
    color:'var(--green)',tag:'Learning platform',title:'Edurocks',
    text:['An online learning platform built for young Nigerians, making quality learning easier to reach on any device.',
          'Replace this paragraph with what you built, the problem it solves and your role.'],
    tools:['HTML','CSS','JavaScript'],link:'https://edurocks.vercel.app'
  },
  tonias:{
    color:'var(--yellow)',tag:'Beauty portfolio',title:'Tonia’s Luxe',
    text:['A portfolio website for a hair, nail and cluster lash technician, showing her work and making it simple for clients to get in touch.',
          'Replace this paragraph with the results, such as bookings or enquiries, and any features you added.'],
    tools:['HTML','CSS','JavaScript'],link:'https://tonialuxe.vercel.app'
  },
  aurora:{
    color:'var(--blue)',tag:'Blog platform',title:'Aurora',
    text:['A blog writing platform for creating and publishing posts.',
          'Replace this paragraph with how it works, who it is for and what you learned building it.'],
    tools:['React','Python'],link:''
  }
};

var modal=document.getElementById('modal');
var lastBtn=null;

function openProject(id,btn){
  var p=projects[id];if(!p)return;
  lastBtn=btn;
  document.getElementById('m-top').style.background=p.color;
  document.getElementById('m-tag').textContent=p.tag;
  document.getElementById('m-title').textContent=p.title;
  var text=document.getElementById('m-text');text.innerHTML='';
  p.text.forEach(function(t){var el=document.createElement('p');el.textContent=t;text.appendChild(el)});
  var list=document.getElementById('m-list');list.innerHTML='';
  p.tools.forEach(function(t){var li=document.createElement('li');li.textContent=t;list.appendChild(li)});
  var visit=document.getElementById('m-link');
  if(p.link){visit.href=p.link;visit.target='_blank';visit.rel='noopener noreferrer';visit.style.display=''}
  else{visit.style.display='none'} /* no live site yet: hide the button */
  modal.showModal();
  document.body.style.overflow='hidden';
}
function closeProject(){modal.close()}

document.querySelectorAll('[data-project]').forEach(function(b){
  b.addEventListener('click',function(){openProject(b.dataset.project,b)});
});
document.getElementById('m-close').addEventListener('click',closeProject);
modal.addEventListener('click',function(e){if(e.target===modal)closeProject()}); /* tap outside to close */
modal.addEventListener('close',function(){document.body.style.overflow='';if(lastBtn)lastBtn.focus()});

const scrollers = document.querySelectorAll(".scroller");

if(!window.matchMedia("(prefers-reduced-motion: reduce)").matches){
    addAnimation();
}

function addAnimation(){
    scrollers.forEach((scroller) => {
        scroller.setAttribute("data-animated", true);
        
        const scrollerInner = scroller.querySelector(".scroller__inner");
        const scrollerContent = Array.from(scrollerInner.children);
        
        scrollerContent.forEach((item) => {
            const duplicatedItem = item.cloneNode(true);
            duplicatedItem.setAttribute("aria-hidden", true);
            scrollerInner.appendChild(duplicatedItem);
        })
    });
}

