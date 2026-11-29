---
layout: default
title: CarPlay
permalink: /carplay/
---

<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<link rel="stylesheet" href="{{ '/assets/css/carplay.css' | relative_url }}">

# Connexions CarPlay

Chaque connexion de mon iPhone à la voiture, avec la position et l'adresse estimée. Choisis une période pour charger ses données.

<div class="cp" id="cp">
  <div class="cp-chips" id="cp-chips" role="group" aria-label="Périodes"></div>
  <div class="cp-map">
    <div id="cp-map" role="application" aria-label="Carte des connexions"></div>
    <div class="cp-tools">
      <button id="cp-heat" aria-pressed="false">Heatmap</button>
      <button id="cp-line" aria-pressed="false">Trajet</button>
    </div>
    <div class="cp-badge" id="cp-badge"></div>
  </div>
  <div class="cp-grid">
    <section class="cp-card cp-kpis">
      <div><b id="cp-kn">0</b><span>connexions</span></div>
      <div><b id="cp-kp">0</b><span>lieux</span></div>
      <div><b id="cp-kd">0</b><span>jours actifs</span></div>
    </section>
    <section class="cp-card"><h3>Par heure</h3><div class="cp-bars" id="cp-hour"></div><div class="cp-axis"><span>0h</span><span>6h</span><span>12h</span><span>18h</span><span>23h</span></div></section>
    <section class="cp-card"><h3>Par jour</h3><div class="cp-bars wide" id="cp-dow"></div><div class="cp-axis"><span>lun</span><span>mar</span><span>mer</span><span>jeu</span><span>ven</span><span>sam</span><span>dim</span></div></section>
    <section class="cp-card"><h3>Lieux fréquents</h3><ul class="cp-top" id="cp-top"></ul></section>
    <section class="cp-card cp-wide"><h3>Historique</h3><div class="cp-list" id="cp-list"></div></section>
  </div>
</div>
<script>
window.CARPLAY = {
{%- for month in site.data.carplay %}
{{ month[0] | jsonify }}: [
{%- for r in month[1] -%}
[{{ r.lat | jsonify }},{{ r.lon | jsonify }},{{ r.datetime | jsonify }},{{ r.street | jsonify }},{{ r.city | jsonify }},{{ r.zip | jsonify }},{{ r.country | jsonify }}],
{%- endfor -%}
],
{%- endfor %}
};
</script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet.heat/0.2.0/leaflet-heat.js"></script>
<script src="{{ '/assets/js/carplay.js' | relative_url }}"></script>