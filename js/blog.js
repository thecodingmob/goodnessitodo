/* blog topic filters: built from the posts on the page, so a new post needs no change here.
   A post's topic is the first label in its card header (e.g. "Learning"). */
(function(){
  var bar=document.getElementById('filters');
  var posts=Array.prototype.slice.call(document.querySelectorAll('.post'));
  if(!bar||!posts.length)return;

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
})();
