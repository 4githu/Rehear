<script lang="ts">
  import { onMount } from 'svelte';
  import { API_BASE } from '$lib/config/api';
  type KeyName = 'AZURE_SPEECH_KEY' | 'AZURE_SPEECH_REGION' | 'TYPESAFE_API_KEY' | 'OPENAI_API_KEY' | 'TYPECAST_API_KEY';
  let configured = $state<Record<string, boolean>>({});
  let values = $state<Record<KeyName, string>>({AZURE_SPEECH_KEY:'', AZURE_SPEECH_REGION:'', TYPESAFE_API_KEY:'', OPENAI_API_KEY:'', TYPECAST_API_KEY:''});
  let provider = $state('');
  let sttProvider = $state('');
  let selectedProvider = $state('');
  let status = $state<'loading' | 'ready' | 'denied' | 'locked' | 'error'>('loading');
  let message = $state('');
  let saving = $state(false);
  let password = $state('');
  let unlockError = $state('');
  let unlocking = $state(false);
  const fields: { name: KeyName; title: string; description: string; secret: boolean; optional?: boolean }[] = [
    {name:'AZURE_SPEECH_KEY',title:'Azure Speech 키',description:'발표와 답변의 음성 인식 및 질문 음성 합성에 함께 사용합니다.',secret:true},
    {name:'AZURE_SPEECH_REGION',title:'Azure 지역',description:'Speech 리소스의 지역 코드 (예: koreacentral)',secret:false},
    {name:'TYPESAFE_API_KEY',title:'TypeSafe Jev 키',description:'발표 중 발화 구간 평가에 사용합니다.',secret:true},
    {name:'OPENAI_API_KEY',title:'OpenAI 키',description:'발표 후 GPT 종합 피드백과 질문 생성에 사용합니다.',secret:true},
    {name:'TYPECAST_API_KEY',title:'Typecast 키',description:'향후 실시간 청중 음성 기능을 연결할 때 사용합니다.',secret:true,optional:true}
  ];
  async function load() {
    try {
      const response = await fetch(`${API_BASE}/odi/db/operator/secrets`, {credentials:'include',cache:'no-store'});
      if (response.status === 428) { status='locked'; return; }
      if (response.status === 401 || response.status === 403) { status='denied'; return; }
      if (!response.ok) throw new Error();
      const data = await response.json();
      configured=data.configured; values.AZURE_SPEECH_REGION=data.region || ''; provider=data.evaluation_provider; selectedProvider=provider === 'jev' ? 'jev' : 'gpt'; sttProvider=data.stt_provider; regionAtLoad=data.region || ''; status='ready';
    } catch { status='error'; }
  }
  onMount(load);
  async function unlock() {
    if (!password || unlocking) return;
    unlocking=true; unlockError='';
    try {
      const response=await fetch(`${API_BASE}/odi/db/operator/unlock`, {method:'POST',credentials:'include',headers:{'content-type':'application/json'},body:JSON.stringify({password})});
      if (!response.ok) { unlockError = response.status === 429 ? '시도 횟수를 초과했습니다. 잠시 후 다시 시도해 주세요.' : '추가 비밀번호를 확인해 주세요.'; return; }
      password=''; await load();
    } catch { unlockError='인증하지 못했습니다. 다시 시도해 주세요.'; }
    finally { unlocking=false; }
  }
  async function save() {
    const changed = Object.fromEntries(Object.entries(values).filter(([key,value]) => value.trim() && (key !== 'AZURE_SPEECH_REGION' || value.trim() !== regionAtLoad)));
    if (selectedProvider !== (provider === 'jev' ? 'jev' : 'gpt')) changed.EVC_EVALUATION_PROVIDER = selectedProvider;
    if (!Object.keys(changed).length) { message='변경할 항목을 입력해 주세요.'; return; }
    saving=true; message='';
    try {
      const response=await fetch(`${API_BASE}/odi/db/operator/secrets`, {method:'POST',credentials:'include',headers:{'content-type':'application/json'},body:JSON.stringify({values:changed})});
      if (!response.ok) throw new Error();
      for (const field of fields) if (field.secret) values[field.name]='';
      await load(); message='저장했습니다. 이후 새로 시작하는 요청부터 적용됩니다.';
    } catch { message='저장하지 못했습니다. 권한과 입력값을 확인한 뒤 다시 시도해 주세요.'; }
    finally { saving=false; }
  }
  let regionAtLoad = $state('');
</script>
<svelte:head><title>서비스 연결 설정 | Re:hear</title><meta name="robots" content="noindex,nofollow" /></svelte:head>
<main>
  <header><a href="/odi" class="brand">Re:hear</a><span>운영 설정</span></header>
  <section>
    <h1>서비스 연결 설정</h1>
    <p class="intro">리히어가 사용하는 서비스의 키를 등록하고 변경합니다.</p>
    {#if status === 'loading'}<p>설정을 불러오는 중입니다.</p>
    {:else if status === 'denied'}<div class="notice"><strong>운영 계정 로그인이 필요합니다.</strong><p>권한이 있는 계정으로 로그인해 주세요.</p><a class="login" href="/login?next=%2Fsecret-settings">로그인하기</a></div>
    {:else if status === 'locked'}<form onsubmit={(e) => {e.preventDefault(); void unlock();}}><div class="field"><label for="operator-password">운영진 추가 비밀번호</label><p>운영 설정을 열기 위해 추가 인증이 필요합니다.</p><input id="operator-password" type="password" bind:value={password} autocomplete="current-password" /></div>{#if unlockError}<p role="alert">{unlockError}</p>{/if}<div class="actions"><span></span><button type="submit" disabled={unlocking || !password}>{unlocking ? '확인 중…' : '확인'}</button></div></form>
    {:else if status === 'error'}<div class="notice"><strong>설정을 불러오지 못했습니다.</strong><button class="secondary" onclick={load}>다시 시도</button></div>
    {:else}
      <div class="notice"><strong>키는 저장 후 다시 표시되지 않습니다.</strong><p>변경할 항목만 입력하세요. 빈 칸은 기존 설정을 유지합니다.</p></div>
      <form onsubmit={(e) => {e.preventDefault(); void save();}}>
        {#each fields as field}
          <div class="field"><div class="heading"><label for={field.name}>{field.title}</label><span class:active={configured[field.name]}>{configured[field.name] ? '등록됨' : field.optional ? '선택' : '미등록'}</span></div><p>{field.description}</p><input id={field.name} type={field.secret ? 'password' : 'text'} bind:value={values[field.name]} autocomplete="off" spellcheck="false" placeholder={field.secret && configured[field.name] ? '변경할 때만 새 키를 입력하세요' : field.secret ? '키 입력' : '지역 코드 입력'} />
          {#if field.name === 'TYPESAFE_API_KEY'}<label class="provider-label" for="evaluation-provider">발화 구간 평가 방식</label><select id="evaluation-provider" bind:value={selectedProvider}><option value="jev">Jev</option><option value="gpt">GPT</option></select><p class="detail">현재 사용 중: {provider === 'jev' ? 'Jev' : 'GPT'} · 저장 후 새 요청부터 적용됩니다.</p>{/if}
          {#if field.name === 'AZURE_SPEECH_REGION'}<p class="detail">현재 기본 음성 인식: {sttProvider === 'azure' ? 'Azure' : sttProvider}</p>{/if}</div>
        {/each}
        <div class="actions"><p role="status">{message}</p><button type="submit" disabled={saving}>{saving ? '저장 중…' : '변경사항 저장'}</button></div>
      </form>
    {/if}
  </section>
</main>
<style>
  :global(body){margin:0;background:#f6f7fb;color:#141832;font-family:Pretendard,'Noto Sans KR',sans-serif}main{min-height:100vh}header{height:64px;display:flex;align-items:center;gap:16px;padding:0 max(24px,calc((100vw - 880px)/2));background:#090c36;color:#c5c9f4;font-size:14px}.brand{font-size:22px;font-weight:700;color:#fff;text-decoration:none}section{max-width:760px;margin:0 auto;padding:48px 24px 80px}h1{font-size:30px;margin:0 0 8px}.intro{color:#626b7d;margin:0 0 28px}.notice{background:#eeefff;border-radius:12px;padding:18px 20px;color:#353d75;margin-bottom:24px}.notice p{margin:6px 0 0;line-height:1.5}form{background:white;border:1px solid #e4e6ef;border-radius:16px;padding:8px 24px}.field{padding:22px 0;border-bottom:1px solid #e9eaf0}.heading{display:flex;align-items:center;justify-content:space-between;gap:10px}.heading label{font-weight:700;font-size:17px}.heading span{font-size:12px;color:#737b8c;background:#f0f1f4;border-radius:20px;padding:5px 9px}.heading span.active{color:#3158bd;background:#eaf0ff}.field p{font-size:14px;color:#6b7282;margin:7px 0 12px;line-height:1.5}.field .detail{margin:8px 0 0;font-size:13px}input{box-sizing:border-box;width:100%;height:46px;border:1px solid #cfd5e2;border-radius:8px;padding:0 12px;font-size:15px;color:#20243a}select{width:100%;height:46px;border:1px solid #cfd5e2;border-radius:8px;padding:0 12px;background:#fff;font-size:15px;color:#20243a}.provider-label{display:block;margin:16px 0 8px;font-size:14px;font-weight:600}input:focus,select:focus{outline:2px solid #807dfe;outline-offset:1px}.actions{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:20px 0}.actions p{margin:0;font-size:14px;color:#454c60}button,.login{border:0;border-radius:8px;background:#3532db;color:white;padding:13px 22px;font-size:15px;font-weight:700;white-space:nowrap;cursor:pointer;text-decoration:none}button:disabled{opacity:.5}.secondary{margin-top:16px}.login{display:inline-block;margin-top:16px}@media(max-width:550px){section{padding:32px 16px 60px}form{padding:4px 16px}.actions{align-items:stretch;flex-direction:column}.actions button{width:100%}}
</style>
