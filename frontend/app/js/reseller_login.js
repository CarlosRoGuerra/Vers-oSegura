
    document.getElementById('go').onclick = async ()=>{
      const r = await fetch('/api/reseller/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:email.value, password: pass.value})});
      if(!r.ok){ err.textContent = 'Login inválido'; return; }
      location.href='/reseller';
    };