/* Admin page logic. The password and CSRF token live in page memory only —
   never in web storage, and the GitHub token never reaches the browser. */
(function(){
  var csrf=null;
  var statusEl=document.getElementById('admin-status');
  var setupCard=document.getElementById('setup-card');
  var loginForm=document.getElementById('login-form');
  var app=document.getElementById('admin-app');
  var logoutBtn=document.getElementById('logout-btn');

  function showStatus(msg,isError,commitUrl){
    statusEl.textContent='';
    statusEl.className=isError?'err':'';
    if(!msg)return;
    statusEl.appendChild(document.createTextNode(msg));
    if(commitUrl){
      statusEl.appendChild(document.createTextNode(' '));
      var a=document.createElement('a');
      a.href=commitUrl;a.target='_blank';a.rel='noopener noreferrer';
      a.textContent='View the commit on GitHub';
      statusEl.appendChild(a);
    }
    statusEl.scrollIntoView({behavior:'smooth',block:'nearest'});
  }

  function api(action,payload){
    var body=Object.assign({action:action},payload||{});
    var headers={'Content-Type':'application/json','X-Admin-Request':'1'};
    if(csrf)headers['X-CSRF-Token']=csrf;
    return fetch('/api/admin',{
      method:'POST',headers:headers,credentials:'same-origin',
      body:JSON.stringify(body)
    }).then(function(res){
      return res.json().catch(function(){return {}}).then(function(data){
        if(!res.ok||!data.ok){
          var msg=data.error||'Something went wrong. Please try again.';
          if(data.errors){
            msg=Object.values(data.errors).join(' ');
          }
          var err=new Error(msg);err.status=res.status;throw err;
        }
        return data;
      });
    });
  }

  function showLogin(){loginForm.hidden=false;app.hidden=true;logoutBtn.classList.add('is-hidden')}
  function showApp(){loginForm.hidden=true;app.hidden=false;logoutBtn.classList.remove('is-hidden')}

  function renderList(el,items,detail){
    el.innerHTML='';
    if(!items.length){
      var empty=document.createElement('li');empty.textContent='Nothing yet.';
      el.appendChild(empty);return;
    }
    items.forEach(function(item){
      var li=document.createElement('li');
      li.textContent=item.title||'(untitled)';
      var small=document.createElement('small');
      small.textContent=detail(item);
      li.appendChild(small);
      el.appendChild(li);
    });
  }

  function loadContent(){
    return api('list').then(function(data){
      renderList(document.getElementById('project-list'),data.projects||[],
        function(p){return p.category||''});
      renderList(document.getElementById('post-list'),data.posts||[],
        function(p){return (p.date||'')+(p.topic?' · '+p.topic:'')});
    }).catch(function(err){
      if(err.status===401){showLogin();showStatus('Please log in again.',true)}
      else showStatus(err.message,true);
    });
  }

  function setToday(today){
    var date=document.getElementById('b-date');
    if(today&&!date.value)date.value=today;
  }

  api('status').then(function(data){
    setToday(data.today);
    if(!data.configured){
      setupCard.hidden=false;
      var list=document.getElementById('setup-missing');
      (data.missing||[]).forEach(function(name){
        var li=document.createElement('li');
        var code=document.createElement('code');code.textContent=name;
        li.appendChild(code);list.appendChild(li);
      });
      showStatus('Setup needed before you can log in.',true);
      return;
    }
    if(data.authenticated){
      csrf=data.csrf;showApp();loadContent();
    }else{
      showLogin();
    }
  }).catch(function(){
    showLogin();
    showStatus('Could not reach the admin backend. If you are viewing this '+
      'locally, it only runs on Vercel (or vercel dev).',true);
  });

  loginForm.addEventListener('submit',function(e){
    e.preventDefault();
    var btn=document.getElementById('login-btn');
    btn.disabled=true;showStatus('Logging in…',false);
    api('login',{password:document.getElementById('password').value})
      .then(function(data){
        csrf=data.csrf;setToday(data.today);
        document.getElementById('password').value='';
        showApp();showStatus('Logged in. What are we adding today?',false);
        loadContent();
      })
      .catch(function(err){showStatus(err.message,true)})
      .then(function(){btn.disabled=false});
  });

  logoutBtn.addEventListener('click',function(){
    api('logout').catch(function(){}).then(function(){
      csrf=null;showLogin();showStatus('Logged out.',false);
    });
  });

  /* tabs */
  var tabProject=document.getElementById('tab-project');
  var tabPost=document.getElementById('tab-post');
  var projectForm=document.getElementById('project-form');
  var postForm=document.getElementById('post-form');
  function selectTab(which){
    var isProject=which==='project';
    tabProject.setAttribute('aria-pressed',isProject?'true':'false');
    tabPost.setAttribute('aria-pressed',isProject?'false':'true');
    projectForm.hidden=!isProject;
    postForm.hidden=isProject;
  }
  tabProject.addEventListener('click',function(){selectTab('project')});
  tabPost.addEventListener('click',function(){selectTab('post')});

  /* image preview + reading the upload as base64 for the API */
  var imageInput=document.getElementById('p-image');
  var preview=document.getElementById('p-preview');
  var imageData='';
  imageInput.addEventListener('change',function(){
    imageData='';
    preview.classList.add('is-hidden');
    var file=imageInput.files&&imageInput.files[0];
    if(!file)return;
    if(file.size>1500000){
      showStatus('That image is over 1.5 MB. Please use a smaller one.',true);
      imageInput.value='';return;
    }
    preview.src=URL.createObjectURL(file);
    preview.classList.remove('is-hidden');
    var reader=new FileReader();
    reader.onload=function(){imageData=String(reader.result||'')};
    reader.onerror=function(){showStatus('That image could not be read.',true)};
    reader.readAsDataURL(file);
  });

  projectForm.addEventListener('submit',function(e){
    e.preventDefault();
    var btn=document.getElementById('project-btn');
    btn.disabled=true;showStatus('Publishing project…',false);
    api('add_project',{
      title:document.getElementById('p-title').value,
      category:document.getElementById('p-category').value,
      description:document.getElementById('p-description').value,
      details:document.getElementById('p-details').value,
      url:document.getElementById('p-url').value,
      tools:document.getElementById('p-tools').value,
      highlights:document.getElementById('p-highlights').value,
      imageData:imageData,
      imageUrl:document.getElementById('p-image-url').value,
      accent:document.getElementById('p-accent').value,
      order:document.getElementById('p-order').value,
      featured:document.getElementById('p-featured').checked
    }).then(function(data){
      showStatus(data.message,false,data.commitUrl);
      projectForm.reset();imageData='';
      preview.classList.add('is-hidden');
      loadContent();
    }).catch(function(err){
      if(err.status===401)showLogin();
      showStatus(err.message,true);
    }).then(function(){btn.disabled=false});
  });

  /* slug auto-fill from the title until the user edits it themselves */
  var titleInput=document.getElementById('b-title');
  var slugInput=document.getElementById('b-slug');
  var slugTouched=false;
  slugInput.addEventListener('input',function(){slugTouched=true});
  titleInput.addEventListener('input',function(){
    if(slugTouched)return;
    slugInput.value=titleInput.value.toLowerCase()
      .normalize('NFKD').replace(/[\u0300-\u036f]/g,'')
      .replace(/[^a-z0-9]+/g,'-').replace(/^-+|-+$/g,'').slice(0,70);
  });

  postForm.addEventListener('submit',function(e){
    e.preventDefault();
    var btn=document.getElementById('post-btn');
    btn.disabled=true;showStatus('Publishing blog post…',false);
    api('add_post',{
      title:titleInput.value,
      slug:slugInput.value,
      date:document.getElementById('b-date').value,
      topic:document.getElementById('b-topic').value,
      excerpt:document.getElementById('b-excerpt').value,
      body:document.getElementById('b-body').value
    }).then(function(data){
      showStatus(data.message,false,data.commitUrl);
      var date=document.getElementById('b-date').value;
      postForm.reset();slugTouched=false;
      document.getElementById('b-date').value=date;
      loadContent();
    }).catch(function(err){
      if(err.status===401)showLogin();
      showStatus(err.message,true);
    }).then(function(){btn.disabled=false});
  });
})();
