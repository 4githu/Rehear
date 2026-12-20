<script lang="ts">
  import { locale } from "$lib/odi/i18n";
  const apk =
    "https://github.com/4githu/Rehear/releases/download/quest-v2/Rehear_Bora_Jev_V2.apk";

  import logo from "$lib/odi/icons/LOGO.svg";
  let { expanded = false, compact = false }: { expanded?: boolean; compact?: boolean } = $props();
</script>

<div class="download-wrap" class:compact>
  <a
    class="quest-download"
    class:expanded
    class:compact
    href={apk}
    data-sveltekit-reload
    rel="noreferrer"
    ><span class="brand"><img alt="" src={logo} /></span><span class="info"
      ><strong>Re:hear</strong><span>Meta Quest · APK · 1.37 GB</span></span
    ><span class="get"
      ><svg
        width="20"
        height="20"
        viewBox="0 0 24 24"
        stroke="currentColor"
        fill="none"
        stroke-width="2"
        stroke-linecap="round"
        stroke-linejoin="round"
        ><path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4" /></svg
      ><b>{$locale === "en" ? "Download" : "앱 다운로드"}</b></span
    ></a
  >
</div>

<style>
  .download-wrap {
    container-type: inline-size;
    width: min(450px, 100%);
    max-width: 100%;
  }
  .download-wrap:has(.expanded) {
    width: 100%;
  }
  .download-wrap.compact {
    width: min(320px, 100%);
    min-width: 0;
  }
  .quest-download:focus-visible {
    outline: 3px solid #03f;
    outline-offset: 3px;
  }
  a.quest-download {
    display: flex;
    gap: 15px;
    align-items: center;
    justify-content: flex-start;
    width: 450px;
    max-width: 100%;
    background: linear-gradient(115deg, #fff, #edf2ff);
    border: 1px solid #c7d6ff;
    border-radius: 18px;
    box-shadow: 0 5px 18px #2048b011;
    padding: 16px;
    color: #091335;
    text-align: left;
    flex-wrap: nowrap;
    text-decoration: none;
    box-sizing: border-box;
  }
  .brand {
    background: linear-gradient(140deg, #507fff, #002bff 65%, #001ac0);
    width: 64px;
    height: 64px;
    flex: none;
    border-radius: 16px;
    display: grid;
    place-items: center;
    box-shadow:
      inset 0 1px 3px #ffffff66,
      0 3px 7px #0436bc24;
  }
  .brand img {
    width: 36px;
    height: 39px;
    object-fit: cover;
    object-position: left;
    max-width: none;
  }
  .info strong,
  .info span {
    display: block;
  }
  .info strong {
    font-size: 24px;
    letter-spacing: -0.8px;
    line-height: 1.24;
  }
  .info span {
    font-size: 13px;
    font-weight: 500;
    color: #434f71;
    margin-top: 4px;
  }
  .get {
    margin-left: auto;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    background: #03f;
    color: white;
    border-radius: 24px;
    padding: 12px 18px;
    font-size: 16px;
  }
  .quest-download:hover .get {
    background: #0018bf;
  }
  a.expanded {
    width: 100%;
  }
  a.compact {
    width: 100%;
    min-height: 50px;
    padding: 5px 8px;
    gap: 8px;
    border-radius: 8px;
    box-shadow: none;
  }
  .compact .brand { width: 34px; height: 34px; border-radius: 8px; }
  .compact .brand img { width: 21px; height: 25px; }
  .compact .info { min-width: 0; }
  .compact .info strong { font-size: 15px; }
  .compact .info span { font-size: 11px; margin-top: 2px; }
  .compact .get { padding: 8px 10px; font-size: 13px; white-space: nowrap; }
  .compact .get svg { width: 16px; height: 16px; }
  @container (max-width:420px) {
    a.quest-download:not(.compact) {
      flex-wrap: wrap;
      gap: 12px;
      padding: 14px;
    }
    a:not(.compact) .get {
      width: 100%;
    }
    a:not(.compact) .brand {
      width: 54px;
      height: 54px;
    }
    a:not(.compact) .info strong {
      font-size: 21px;
    }
    a:not(.compact) .info span {
      font-size: 12px;
    }
  }
  @container (max-width: 260px) {
    a.compact { flex-wrap: wrap; }
    .compact .get { width: 100%; }
  }
</style>
