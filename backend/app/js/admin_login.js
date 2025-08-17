
  document.getElementById('login').onclick = async () => {
    err.textContent = '';
    const r = await fetch('/api/auth/login',{
      method:'POST',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({email:email.value, password:pass.value, otp: otp.value || null})
    });
    const j = await r.json().catch(()=>({}));
    if (j.otp_required) {
      err.textContent = 'Informe o código do seu app de autenticação (OTP).';
      return;
    }
    if (!r.ok) { err.textContent = j.detail || 'Login inválido'; return; }
    // CSRF cookie já veio no Set-Cookie; redireciona
    location.href='/admin';
  };
