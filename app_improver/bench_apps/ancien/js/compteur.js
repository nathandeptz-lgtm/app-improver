// Compteur de visites « maison » : appel synchrone bloquant.
(function () { var t = Date.now(); while (Date.now() - t < 300) {} window.visites = 1234; })();
