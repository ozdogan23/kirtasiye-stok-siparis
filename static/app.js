// Sayfadaki küçük etkileşimler.
// Güvenlik politikası (CSP) sayfa içine yazılmış <script> ve onclick="..." kodlarını
// çalıştırmaz; bu yüzden bütün JavaScript bu dosyada durur.

// 1) Silme / iptal gibi geri alınamayan işlemlerden önce onay sor
//    <form data-onay="Bu kategori silinsin mi?"> ...
document.querySelectorAll("form[data-onay]").forEach(function (form) {
  form.addEventListener("submit", function (olay) {
    if (!window.confirm(form.dataset.onay)) {
      olay.preventDefault();
    }
  });
});

// 2) Yeni sipariş formunda "+ Satır ekle": son satırı kopyalayıp boş hâliyle ekler
const satirEkle = document.getElementById("satir-ekle");
if (satirEkle) {
  satirEkle.addEventListener("click", function () {
    const govde = document.querySelector("#kalemler tbody");
    const yeni = govde.rows[govde.rows.length - 1].cloneNode(true);
    yeni.querySelector("select").value = "";
    yeni.querySelector("input").value = "";
    govde.appendChild(yeni);
  });
}

// 3) Raporlar sayfasındaki aylık giriş-çıkış grafiği.
//    Veri, sunucudan <script type="application/json"> içinde gelir (|tojson ile).
const grafikVerisi = document.getElementById("grafik-verisi");
const grafikAlani = document.getElementById("aylikGrafik");
if (grafikVerisi && grafikAlani && window.Chart) {
  const grafik = JSON.parse(grafikVerisi.textContent);
  new Chart(grafikAlani, {
    type: "bar",
    data: {
      labels: grafik.aylar,
      datasets: [
        { label: "Giriş", data: grafik.giris, backgroundColor: "#2f7d5b" },
        { label: "Çıkış", data: grafik.cikis, backgroundColor: "#c0563b" }
      ]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      scales: { y: { beginAtZero: true, title: { display: true, text: "Adet" } } }
    }
  });
}
