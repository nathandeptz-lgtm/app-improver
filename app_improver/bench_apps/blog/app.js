// Injecte une bannière tardive (décalage de mise en page) et fait du travail inutile au démarrage.
setTimeout(function(){ var b=document.querySelector('.banner'); if(b){ b.style.height='120px'; b.style.background='#fde68a'; b.textContent='Promo : -20 % sur les abonnements'; } }, 800);
var s=0; for (var i=0;i<4e7;i++){ s+=i%7; }
