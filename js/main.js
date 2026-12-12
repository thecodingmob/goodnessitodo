/* contact form: validates in the browser first, then sends the message to the backend */
var API_URL='/api/contact';

var form=document.getElementById('form');
var statusEl=document.getElementById('status');
var sendBtn=form.querySelector('button[type="submit"]');
var formStartedAt=Date.now();

function showStatus(msg,isError){
  statusEl.textContent=msg;
  statusEl.className=isError?'err':'';
}

/* profile images: if one fails to load, remove it so the coloured fallback (and "GI") shows.
   This replaces the old inline onerror handlers, which a strict CSP would block. */
document.querySelectorAll('img[data-remove-on-error]').forEach(function(img){
  function drop(){img.remove()}
  img.addEventListener('error',drop);
  if(img.complete&&img.naturalWidth===0)drop();
});

/* mirrors the server rules in api/contact.py so visitors get instant feedback */
function validateForm(){
  var name=document.getElementById('name');
  var email=document.getElementById('email');
  var message=document.getElementById('message');
  var checks=[
    [name,name.value.trim().replace(/\s+/g,' ').length>=1&&name.value.trim().replace(/\s+/g,' ').length<=100,'Please enter your name.'],
    [email,email.value.trim().length<=254&&/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.value.trim()),'Please enter a valid email address.'],
    [message,message.value.trim().length>=5&&message.value.trim().length<=5000,'Your message should be between 5 and 5000 characters.']
  ];
  for(var i=0;i<checks.length;i++){
    var field=checks[i][0],ok=checks[i][1];
    field.setAttribute('aria-invalid',ok?'false':'true');
    if(!ok){showStatus(checks[i][2],true);field.focus();return false}
  }
  return true;
}

form.addEventListener('submit',function(e){
  e.preventDefault();
  if(!validateForm())return; /* never show "Sending..." for a message we already know is invalid */

  sendBtn.disabled=true;
  showStatus('Sending...',false);

  var payload={
    name:document.getElementById('name').value,
    email:document.getElementById('email').value,
    project_type:document.getElementById('project_type').value,
    timeline:document.getElementById('timeline').value,
    message:document.getElementById('message').value,
    hp_check_7f3:document.getElementById('hp_check_7f3').value, /* hidden spam trap, must stay empty */
    form_elapsed_ms:Date.now()-formStartedAt
  };

  var controller=('AbortController' in window)?new AbortController():null;
  var timer=controller?setTimeout(function(){controller.abort()},15000):null;

  fetch(API_URL,{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify(payload),
    signal:controller?controller.signal:undefined
  })
  .then(function(res){
    return res.json().catch(function(){return {}}).then(function(data){return {res:res,data:data}});
  })
  .then(function(r){
    if(r.res.ok&&r.data.ok){
      form.reset();
      formStartedAt=Date.now();
      ['name','email','message'].forEach(function(id){
        document.getElementById(id).removeAttribute('aria-invalid');
      });
      showStatus('Thanks! Your message has been sent. I’ll reply soon.',false);
    }else{
      var msg=r.data.error;
      if(!msg&&r.data.errors){msg=Object.values(r.data.errors)[0]}
      showStatus(msg||'Something went wrong. Please try again.',true);
    }
  })
  .catch(function(err){
    if(err&&err.name==='AbortError'){
      showStatus('That took too long to send. Please try again, or email me directly.',true);
    }else{
      showStatus('Could not reach the server. Check your connection and try again.',true);
    }
  })
  .then(function(){
    if(timer)clearTimeout(timer);
    sendBtn.disabled=false;
  });
});

/* project modal: edit the text below for each project */
var projects={
  brandme:{
    colorClass:'m-top-pink',tag:'Agency site',title:'BrandME',
    image:'img/projects/brandme.jpg',imageAlt:'Screenshot of the BrandME website',
    text:['A done-for-you web design and development service for small businesses and SMEs. Clients get a professional website delivered in 7 days or less, without having to handle any of the technical work.',
          'Each site is fast, mobile-friendly, and built around practical features like WhatsApp-connected quote forms and Meta and TikTok pixel integration.'],
    tools:['HTML','CSS','JavaScript','WhatsApp forms','Meta Pixel','TikTok Pixel'],link:'https://brandme.com.ng'
  },
  tonias:{
    colorClass:'m-top-yellow',tag:'Beauty portfolio',title:'Tonia’s Luxe',
    image:'img/projects/tonias-luxe.jpg',imageAlt:'Screenshot of the Tonia’s Luxe website',
    text:['A portfolio website for Anthonia, a nail technician, cluster lash tech and hair stylist who runs Tonia’s Luxe. It covers her services, pricing and recent work, with a Book Now link.',
          'Built with HTML, CSS and JavaScript.'],
    tools:['HTML','CSS','JavaScript'],link:'https://tonialuxe.vercel.app'
  }
};

var modal=document.getElementById('modal');
var lastBtn=null;

function openProject(id,btn){
  var p=projects[id];if(!p)return;
  lastBtn=btn;
  document.getElementById('m-top').className='m-top '+p.colorClass;
  document.getElementById('m-tag').textContent=p.tag;
  document.getElementById('m-title').textContent=p.title;
  var shot=document.getElementById('m-img');
  if(p.image){shot.src=p.image;shot.alt=p.imageAlt||'';shot.classList.remove('is-hidden')}
  else{shot.removeAttribute('src');shot.classList.add('is-hidden')}
  var text=document.getElementById('m-text');text.innerHTML='';
  p.text.forEach(function(t){var el=document.createElement('p');el.textContent=t;text.appendChild(el)});
  var list=document.getElementById('m-list');list.innerHTML='';
  list.classList.toggle('is-hidden',!p.tools.length);
  p.tools.forEach(function(t){var li=document.createElement('li');li.textContent=t;list.appendChild(li)});
  var visit=document.getElementById('m-link');
  if(p.link){visit.href=p.link;visit.target='_blank';visit.rel='noopener noreferrer';visit.classList.remove('is-hidden')}
  else{visit.classList.add('is-hidden')} /* no live site yet: hide the button */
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

    /* tag widths change when the custom fonts swap in, so measure again once they arrive */
    if(document.fonts && document.fonts.ready){
        document.fonts.ready.then(function(){
            if(!window.matchMedia("(prefers-reduced-motion: reduce)").matches){
                scrollers.forEach(buildScroller);
            }
        });
    }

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
