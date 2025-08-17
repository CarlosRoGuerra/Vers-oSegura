  const $ = (s)=>document.querySelector(s);
  const fmtBRL = (n)=>Number(n).toLocaleString('pt-BR',{style:'currency',currency:'BRL'});
  async function loadMe(){
  const r = await fetch('/api/admin/profile');
  if(r.ok){ const j = await r.json(); document.getElementById('meName').textContent = j.me.name || j.me.email; }
  }
  // tabs
  document.querySelectorAll('.tab').forEach(btn=>btn.onclick=()=>{
    document.querySelectorAll('.tab').forEach(b=>b.classList.remove('bg-purple-700/60','active'));
    btn.classList.add('bg-purple-700/60','active');
    document.querySelectorAll('.tabpane').forEach(p=>p.classList.add('hidden'));
    document.getElementById('tab-'+btn.dataset.tab).classList.remove('hidden');
  });

  $('#logout').onclick = async ()=>{ await fetch('/api/auth/logout',{method:'POST'}); location.href='/admin/login'; };

  async function fetchUsd(){
    const r = await fetch('/api/admin/usdbrl'); if(!r.ok){ $('#usdNow').textContent='erro'; return; }
    const j = await r.json(); $('#usdNow').textContent = j.rate.toLocaleString('pt-BR',{style:'currency',currency:'BRL'});
  }
  $('#btnRefreshUsd').onclick = fetchUsd;

  async function loadSummary(){
    const r = await fetch('/api/admin/summary'); if(!r.ok){ location.href='/admin/login'; return; }
    const j = await r.json();
    const s = j.stats; const recent = j.orders;

    $('#salesBall').className = 'w-3 h-3 rounded-full ' + (s.sales_active ? 'bg-green-400':'bg-red-400');
    $('#salesText').textContent = s.sales_active ? 'VENDAS ATIVAS' : 'VENDAS PAUSADAS';
    $('#toggleSales').textContent = s.sales_active ? 'Pausar Vendas' : 'Ativar Vendas';

    $('#todayOrders').textContent = s.today.orders;
    $('#todayRevenue').textContent = fmtBRL(s.today.revenue);
    $('#monthOrders').textContent = s.month.orders;
    $('#monthRevenue').textContent = fmtBRL(s.month.revenue);

    // chart
    const labels = s.last30d.map(d=>d.day); const values = s.last30d.map(d=>d.revenue);
    if(window._chart){ window._chart.destroy(); }
    window._chart = new Chart(document.getElementById('chart30d').getContext('2d'), {
      type: 'line', data: { labels, datasets: [{ label:'Faturamento', data: values }]},
      options: { scales:{ y:{ beginAtZero:true } } }
    });

    // recent
    $('#recentOrders').innerHTML = j.orders.map(o=>`
      <div class="flex items-center justify-between bg-purple-900/50 border border-purple-800 rounded-xl px-4 py-3">
        <div>
          <div class="font-mono text-sm">#${o.order_id.slice(0,8)}</div>
          <div class="text-purple-300 text-sm">Kako ID: ${o.kako_id}</div>
        </div>
        <div class="text-right">
          <div class="font-semibold">${fmtBRL(o.price)}</div>
          <div class="text-xs ${o.status==='paid_and_recharged'?'text-green-300':'text-yellow-300'}">${o.status}</div>
        </div>
      </div>`).join('');
  }

  $('#btnReload').onclick = loadSummary;

  $('#toggleSales').onclick = async ()=>{ await fetch('/api/admin/toggle-sales',{method:'POST'}); await loadSummary(); };

  async function loadPacks(){
    const r = await fetch('/api/admin/packages'); const d = await r.json();
    $('#packsGrid').innerHTML = d.packages.map(p=>`
      <div class="rounded-2xl border border-purple-700/50 bg-purple-950/60 p-4">
        <div class="flex items-center justify-between">
          <div class="font-semibold">${(p.coins).toLocaleString('pt-BR')} Moedas</div>
          <div class="flex items-center gap-2">
            <span class="text-xs px-2 py-1 rounded ${p.active? 'bg-green-600':'bg-gray-600'}">${p.active? 'Ativo':'Inativo'}</span>
            <button class="del bg-red-600/80 hover:bg-red-600 text-xs px-2 py-1 rounded" data-id="${p.id}">Excluir</button>
          </div>
        </div>
        <div class="mt-2 text-sm text-purple-300">ID: ${p.id}</div>
        <div class="mt-2">Preço: R$ <input type="number" step="0.01" value="${Number(p.price).toFixed(2)}" class="inp price bg-purple-900/60 border border-purple-700 rounded px-2 py-1 w-28"></div>
        <div class="mt-2">Ordem: <input type="number" value="${p.sort}" class="inp sort bg-purple-900/60 border border-purple-700 rounded px-2 py-1 w-20"></div>
        <div class="mt-2"><label class="inline-flex items-center gap-2 text-sm"><input type="checkbox" class="inp active" ${p.active? 'checked':''}> Ativo</label></div>
        <input type="hidden" class="inp id" value="${p.id}">
      </div>
    `).join('');
    // bind exclusão
    document.querySelectorAll('#packsGrid .del').forEach(btn=>{
      btn.onclick = async () => {
        const pid = btn.dataset.id;
        if (!confirm('Excluir pacote ' + pid + '?')) return;
        const r = await fetch('/api/admin/packages/'+encodeURIComponent(pid), {method:'DELETE'});
        if (!r.ok) { alert('Falha ao excluir'); return; }
        loadPacks();
      };
    });
  }

  $('#savePacks').onclick = async ()=>{
    const cards = Array.from(document.querySelectorAll('#packsGrid .rounded-2xl'));
    const payload = {packages: cards.map(card=>({
      id: card.querySelector('.id').value,
      price: parseFloat(card.querySelector('.price').value),
      sort: parseInt(card.querySelector('.sort').value||'1',10),
      active: card.querySelector('.active').checked ? 1 : 0
    }))};
    const r = await fetch('/api/admin/packages',{method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)});
    if(!r.ok){ alert('Erro ao salvar'); return; }
    alert('Pacotes atualizados!'); loadPacks();
  };

  document.getElementById('btnNewPack').onclick = ()=>{
    document.getElementById('newPackBox').classList.remove('hidden');
  };
  document.getElementById('np_cancel').onclick = ()=>{
    document.getElementById('newPackBox').classList.add('hidden');
  };
  document.getElementById('np_save').onclick = async ()=>{
    const payload = {
      id: document.getElementById('np_id').value.trim(),
      coins: parseInt(document.getElementById('np_coins').value||'0',10),
      price: parseFloat(document.getElementById('np_price').value||'0'),
      sort: parseInt(document.getElementById('np_sort').value||'1',10),
      active: document.getElementById('np_active').checked ? 1 : 0
    };
    const r = await fetch('/api/admin/packages', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)});
    if(!r.ok){ const j = await r.json().catch(()=>({})); alert('Erro: ' + (j.detail||'')); return; }
    document.getElementById('newPackBox').classList.add('hidden');
    ['np_id','np_coins','np_price','np_sort'].forEach(id=>document.getElementById(id).value='');
    document.getElementById('np_active').checked = true;
    loadPacks();
  };
    async function loadAdmins(){
    const r = await fetch('/api/admin/admins'); const j = await r.json();
    document.getElementById('adminsList').innerHTML = j.admins.map(a=>`
      <div class="bg-purple-950/60 border border-purple-700/60 rounded-2xl p-4">
        <div class="flex items-center justify-between">
          <div>
            <div class="font-semibold">${a.name}</div>
            <div class="text-purple-300 text-sm">${a.email}</div>
            <div class="text-xs text-purple-400 mt-1">Criado: ${a.created_at?.slice(0,19).replace('T',' ')}</div>
            ${a.last_login? `<div class="text-xs text-purple-400">Último login: ${a.last_login.slice(0,19).replace('T',' ')}</div>`:''}
            <div class="text-xs text-indigo-300 mt-1">Role: ${a.role}</div>
          </div>
          <div class="flex gap-2">
            <button class="edt bg-blue-600/80 hover:bg-blue-600 text-xs px-2 py-1 rounded" data-id="${a.id}" data-name="${a.name}" data-email="${a.email}" data-role="${a.role}">Editar</button>
            <button class="del bg-red-600/80 hover:bg-red-600 text-xs px-2 py-1 rounded" data-id="${a.id}">Excluir</button>
          </div>
        </div>
      </div>`).join('');

    // excluir
    document.querySelectorAll('#adminsList .del').forEach(btn=>{
      btn.onclick = async ()=>{
        if(!confirm('Excluir administrador?')) return;
        const id = btn.dataset.id;
        const r = await fetch('/api/admin/admins/'+id, {method:'DELETE'});
        if(!r.ok){ alert('Falha ao excluir'); return; }
        loadAdmins();
      };
    });

    // editar (prompt simples)
    document.querySelectorAll('#adminsList .edt').forEach(btn=>{
      btn.onclick = async ()=>{
        const id = btn.dataset.id;
        const name = prompt('Nome:', btn.dataset.name) ?? btn.dataset.name;
        const email = prompt('E-mail:', btn.dataset.email) ?? btn.dataset.email;
        const pass = prompt('Nova senha (deixe vazio para manter):', '');
        const role = btn.dataset.role;
        const payload = { name, email, role };
        if(pass) payload.password = pass;
        const r = await fetch('/api/admin/admins/'+id, {
          method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)
        });
        if(!r.ok){ const j = await r.json().catch(()=>({})); alert('Erro: '+(j.detail||r.status)); return; }
        loadAdmins();
      };
    });
  }

  document.getElementById('btnAddAdmin').onclick = ()=>{
    document.getElementById('addAdminBox').classList.remove('hidden');
  };
  document.getElementById('ad_cancel').onclick = ()=>{
    document.getElementById('addAdminBox').classList.add('hidden');
  };
  document.getElementById('ad_save').onclick = async ()=>{
    const payload = {
      name: document.getElementById('ad_name').value.trim(),
      email: document.getElementById('ad_email').value.trim(),
      password: document.getElementById('ad_pass').value,
      role: document.getElementById('ad_role').value
    };
    if(!payload.name || !payload.email || !payload.password){ alert('Preencha nome, email e senha'); return; }
    const r = await fetch('/api/admin/admins', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)});
    if(!r.ok){ const j = await r.json().catch(()=>({})); alert('Erro: '+(j.detail||r.status)); return; }
    document.getElementById('addAdminBox').classList.add('hidden');
    ['ad_name','ad_email','ad_pass'].forEach(id=>document.getElementById(id).value='');
    loadAdmins();
  };
  
  async function loadOrders(){
    const params = new URLSearchParams();
    const st = document.getElementById('f_status')?.value || 'all';
    const df = document.getElementById('f_from')?.value || '';
    const dt = document.getElementById('f_to')?.value || '';
    params.set('status', st);
    if (df) params.set('date_from', df);
    if (dt) params.set('date_to', dt);
    const r = await fetch('/api/admin/orders?' + params.toString());
    const j = await r.json();
    const items = j.orders || [];
    document.getElementById('ordersList').innerHTML = items.map(o=>`
      <div class="bg-purple-950/60 border border-purple-700/60 rounded-2xl p-4">
        <div class="flex justify-between">
          <div>
            <div class="font-mono">#${o.order_id}</div>
            <div class="text-sm text-purple-300">Kako ID: ${o.kako_id}</div>
            <div class="text-xs text-purple-400">Criado: ${o.created_at?.slice(0,19).replace('T',' ')}</div>
          </div>
          <div class="text-right">
            <div class="font-semibold">R$ ${Number(o.price).toFixed(2)}</div>
            <div class="text-xs ${o.status==='paid_and_recharged'?'text-green-300':'text-yellow-300'}">${o.status}</div>
          </div>
        </div>
      </div>`).join('');
  }
  document.getElementById('f_apply').onclick = loadOrders;
  document.getElementById('f_export').onclick = ()=>{
    const st = document.getElementById('f_status')?.value || 'all';
    const df = document.getElementById('f_from')?.value || '';
    const dt = document.getElementById('f_to')?.value || '';
    const params = new URLSearchParams();
    params.set('status', st);
    if (df) params.set('date_from', df);
    if (dt) params.set('date_to', dt);
    window.open('/api/admin/orders/export?' + params.toString(), '_blank');
  };
  async function loadResellers(){
  const r = await fetch('/api/admin/resellers');
  const j = await r.json();
  document.getElementById('globPct').textContent = (j.global_percent ?? 0).toFixed(2);
  document.getElementById('resList').innerHTML = (j.resellers||[]).map(rs=>`
    <div class="bg-purple-950/60 border border-purple-700/60 rounded-2xl p-4">
      <div class="flex items-center justify-between">
        <div class="font-semibold">${rs.name}</div>
        <span class="text-xs px-2 py-1 rounded ${rs.active? 'bg-green-600':'bg-gray-600'}">${rs.active? 'ATIVO':'INATIVO'}</span>
      </div>
      <div class="text-sm text-purple-300">${rs.email}</div>
      <div class="text-sm mt-1">Código: <span class="font-mono">${rs.code}</span></div>
      <div class="text-sm mt-1">Comissão: ${(rs.commission_percent ?? j.global_percent).toFixed(2)}% ${rs.commission_percent==null?'(global)':''}</div>
      <div class="text-xs text-purple-400 mt-1">Criado em: ${rs.created_at?.slice(0,10)}</div>
      <div class="mt-3 flex gap-2">
        <button class="edit bg-blue-600/80 hover:bg-blue-600 text-xs px-2 py-1 rounded" data-id="${rs.id}">Editar</button>
        <button class="del bg-red-600/80 hover:bg-red-600 text-xs px-2 py-1 rounded" data-id="${rs.id}">Excluir</button>
        <button class="pct bg-amber-600/80 hover:bg-amber-600 text-xs px-2 py-1 rounded" data-id="${rs.id}" data-cur="${rs.commission_percent}">Comissão</button>
      </div>
    </div>
  `).join('');

  // editar comissão individual
  document.querySelectorAll('#resList .pct').forEach(b=>b.onclick=async ()=>{
    const rid = b.dataset.id;
    let val = prompt('Informe a % do revendedor (vazio para usar global).', b.dataset.cur ?? '');
    const payload = {};
    if(val===null) return;
    if(val==='') payload.commission_percent = null;
    else payload.commission_percent = parseFloat(val);
    const r = await fetch('/api/admin/resellers/'+rid,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    if(!r.ok){ alert('Erro ao salvar'); return; }
    loadResellers();
  });

  // editar básico
  document.querySelectorAll('#resList .edit').forEach(b=>b.onclick=async ()=>{
    const rid = b.dataset.id;
    const name = prompt('Nome (deixe vazio p/ manter):','');
    const email = prompt('Email (vazio p/ manter):','');
    const code  = prompt('Código (vazio p/ manter):','');
    const pass  = prompt('Nova senha (vazio p/ manter):','');
    const active = confirm('Marcar como ATIVO? (Cancelar = INATIVO)');
    const payload = {};
    if(name) payload.name = name;
    if(email) payload.email = email;
    if(code)  payload.code = code;
    payload.active = active ? 1 : 0;
    if(pass)  payload.password = pass;
    const r = await fetch('/api/admin/resellers/'+rid,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    if(!r.ok){ alert('Erro ao salvar'); return; }
    loadResellers();
  });

  // excluir
  document.querySelectorAll('#resList .del').forEach(b=>b.onclick=async ()=>{
    if(!confirm('Excluir revendedor?')) return;
    const r = await fetch('/api/admin/resellers/'+b.dataset.id,{method:'DELETE'});
    if(!r.ok){ alert('Erro ao excluir'); return; }
    loadResellers();
  });
}

document.getElementById('btnAddRes').onclick = ()=> document.getElementById('formRes').classList.remove('hidden');
document.getElementById('r_cancel').onclick = ()=> document.getElementById('formRes').classList.add('hidden');
document.getElementById('r_save').onclick = async ()=>{
  const payload = {
    name: r_name.value.trim(), email: r_email.value.trim(), password: r_pass.value,
    code: r_code.value.trim().toUpperCase(), active: r_active.checked ? 1:0
  };
  const pct = r_pct.value.trim(); if(pct!=='') payload.commission_percent = parseFloat(pct);
  const rr = await fetch('/api/admin/resellers',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
  if(!rr.ok){ const j=await rr.json().catch(()=>({})); alert('Erro: '+(j.detail||rr.status)); return; }
  document.getElementById('formRes').classList.add('hidden');
  ['r_name','r_email','r_pass','r_code','r_pct'].forEach(id=>document.getElementById(id).value='');
  loadResellers();
};

document.getElementById('btnEditGlob').onclick = async ()=>{
  const cur = document.getElementById('globPct').textContent;
  const v = prompt('Informe a % global:', cur);
  if(v===null) return;
  const r = await fetch('/api/admin/commission',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({percent: parseFloat(v)})});
  if(!r.ok){ alert('Erro'); return; }
  loadResellers();
};
(async function init(){
    await loadMe();
    await loadSummary();
    await fetchUsd();
    await loadPacks();
    await loadOrders();
    await loadResellers();   // <--- NOVO

    const d = new Date(); const pad=(n)=>String(n).padStart(2,'0');
    // opcional: definir mês atual no filtro
    document.getElementById('f_from').value = `${d.getFullYear()}-${pad(d.getMonth()+1)}-01`;
    document.getElementById('f_to').value = `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(new Date(d.getFullYear(), d.getMonth()+1, 0).getDate())}`;
  })();
(function(){
    const getCookie = (name)=>{
      return document.cookie.split('; ').find(r=>r.startsWith(name+'='))?.split('=')[1] || '';
    };
    const origFetch = window.fetch;
    window.fetch = function(url, opts={}){
      const m = (opts.method || 'GET').toUpperCase();
      if (['POST','PUT','PATCH','DELETE'].includes(m)) {
        opts.headers = Object.assign({}, opts.headers || {}, {
          'X-CSRF-Token': decodeURIComponent(getCookie('csrf_token') || '')
        });
      }
      return origFetch(url, opts);
    };
  })();