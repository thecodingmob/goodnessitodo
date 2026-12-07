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
    color:'var(--yellow)',tag:'In progress',title:'Edurocks',
    text:['A learning platform for anyone who wants to start in tech, and for people already in tech who want to refine their knowledge.',
          'This is an early MVP built with HTML, CSS and JavaScript, with no sign-in yet. It is still in progress.'],
    tools:['HTML','CSS','JavaScript'],link:'https://edurocks.vercel.app'
  },
  tonias:{
    color:'var(--pink)',tag:'Nail tech portfolio',title:'Tonia’s Luxe',
    text:['A portfolio website for Anthonia, the nail tech who runs Tonia’s Luxe.',
          'Built with HTML, CSS and JavaScript. Finished.'],
    tools:['HTML','CSS','JavaScript'],link:'https://tonialuxe.vercel.app'
  },
  aurora:{
    color:'var(--yellow)',tag:'Not started',title:'Aurora',
    text:['A blog writing platform. I haven’t started building it yet.'],
    tools:[],link:''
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
  list.style.display=p.tools.length?'':'none';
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

function buildScroller(scroller){
    const inner = scroller.querySelector(".scroller__inner");

    /* remove copies from an earlier run (after a resize) */
    inner.querySelectorAll("[data-clone]").forEach((el) => el.remove());
    scroller.setAttribute("data-animated", "true");

    const originals = Array.from(inner.children);
    const gap = parseFloat(getComputedStyle(inner).columnGap) || 16;
    const setWidth = inner.scrollWidth + gap; /* one full set of tags, including its trailing gap */

    /* each half of the track must be wider than the screen, so no gap ever shows on wide displays */
    const perHalf = Math.max(1, Math.ceil((scroller.clientWidth + gap) / setWidth));
    const copies = perHalf * 2 - 1;

    for(let n = 0; n < copies; n++){
        originals.forEach((item) => {
            const copy = item.cloneNode(true);
            copy.setAttribute("aria-hidden", "true");
            copy.setAttribute("data-clone", "");
            inner.appendChild(copy);
        });
    }

    /* same speed on every screen size: about 90px per second */
    inner.style.animationDuration = (perHalf * setWidth / 90) + "s";
}

function addAnimation(){
    scrollers.forEach(buildScroller);

    /* rebuild when the screen width changes (rotating a phone, resizing a window) */
    let lastWidth = window.innerWidth;
    let timer;
    window.addEventListener("resize", () => {
        clearTimeout(timer);
        timer = setTimeout(() => {
            if(window.innerWidth !== lastWidth){
                lastWidth = window.innerWidth;
                scrollers.forEach(buildScroller);
            }
        }, 200);
    });
}
