<script lang="ts">
  import { locale } from "$lib/odi/i18n";
  const apk =
    "https://github.com/4githu/Rehear/releases/download/quest-v2/Rehear_Bora_Jev_V2.apk";

  import logo from "$lib/odi/icons/LOGO.svg";
  let { expanded = false }: { expanded?: boolean } = $props();
</script>

<div class="download-wrap">
  <a
    class="quest-download"
    class:expanded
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
  @container (max-width:420px) {
    a.quest-download {
      flex-wrap: wrap;
      gap: 12px;
      padding: 14px;
    }
    .get {
      width: 100%;
    }
    .brand {
      width: 54px;
      height: 54px;
    }
    .info strong {
      font-size: 21px;
    }
    .info span {
      font-size: 12px;
    }
  }
</style>
