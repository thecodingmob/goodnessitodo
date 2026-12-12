/* Blog index: rendered from data/posts.json (managed via /admin), with the
   static cards in blog.html as the no-JS / fetch-failed fallback. The admin
   backend regenerates those static cards on publish, so they never drift.
   Topic filters are built from whatever posts are on the page. */
(function(){
  var MONTHS=['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];

  function formatDate(iso){
    var parts=String(iso||'').split('-');
    if(parts.length!==3)return iso||'';
    return Number(parts[2])+' '+MONTHS[Number(parts[1])-1]+' '+parts[0];
  }

  function postCard(post,featured){
    var card=document.createElement('article');
    card.className='card post'+(featured?' featured':'');
    var top=document.createElement('div');
    top.className='top bg-yellow';
    var topic=document.createElement('span');
    topic.textContent=post.topic||'';
    var when=document.createElement('span');
    var time=document.createElement('time');
    time.dateTime=post.date||'';
    time.textContent=formatDate(post.date);
    when.appendChild(time);
    when.appendChild(document.createTextNode(
      ' · '+(post.readingMinutes||1)+' min read'));
    top.appendChild(topic);
    top.appendChild(when);
    var body=document.createElement('div');
    body.className='body';
    var h=document.createElement('h2');
    h.textContent=post.title||'';
    var p=document.createElement('p');
    p.textContent=post.excerpt||'';
    body.appendChild(h);
    body.appendChild(p);
    var foot=document.createElement('div');
    foot.className='foot';
    var a=document.createElement('a');
    a.className='btn';
    a.href=/^blog\/[a-z0-9-]+\.html$/.test(post.url||'')?post.url:'blog.html';
    a.textContent='Read post';
    foot.appendChild(a);
    card.appendChild(top);
    card.appendChild(body);
    card.appendChild(foot);
    return card;
  }

  function buildFilters(){
    var bar=document.getElementById('filters');
    var posts=Array.prototype.slice.call(document.querySelectorAll('.post'));
    if(!bar||!posts.length)return;
    bar.innerHTML='';
    bar.hidden=true;

    function topic(post){
      var el=post.querySelector('.top span');
      return el?el.textContent.trim():'';
    }
    var topics=[];
    posts.forEach(function(post){
      var t=topic(post);
      if(t&&topics.indexOf(t)<0)topics.push(t);
    });
    if(topics.length<2)return; /* one topic needs no filter; the bar stays hidden */

    var buttons=[];
    ['All'].concat(topics).forEach(function(name){
      var b=document.createElement('button');
      b.type='button';
      b.className='filter';
      b.textContent=name;
      b.setAttribute('aria-pressed',name==='All'?'true':'false');
      b.addEventListener('click',function(){apply(name)});
      bar.appendChild(b);
      buttons.push(b);
    });
    function apply(name){
      buttons.forEach(function(b){
        b.setAttribute('aria-pressed',b.textContent===name?'true':'false');
      });
      posts.forEach(function(post){
        post.hidden=name!=='All'&&topic(post)!==name;
      });
    }
    bar.hidden=false;
  }

  fetch('data/posts.json')
    .then(function(res){if(!res.ok)throw new Error('posts');return res.json()})
    .then(function(data){
      var list=((data&&data.posts)||[]).slice();
      if(!list.length)throw new Error('posts');
      list.sort(function(a,b){return String(b.date).localeCompare(String(a.date))});
      var container=document.getElementById('posts-list');
      container.innerHTML='';
      list.forEach(function(post,index){
        container.appendChild(postCard(post,index===0));
      });
      buildFilters();
    })
    .catch(function(){buildFilters()}); /* static fallback cards */
})();
