<script lang="ts">
  import { onMount } from 'svelte';
  import '$lib/odi/styles/typography.css';
  import { observeTypography } from '$lib/odi/styles/observeTypography';
  import { API_BASE } from '$lib/config/api';
  type KeyName = 'AZURE_SPEECH_KEY' | 'AZURE_SPEECH_REGION' | 'AZURE_SPEECH_ENDPOINT' | 'TYPESAFE_API_KEY' | 'OPENAI_API_KEY' | 'TYPECAST_API_KEY';
  type VoiceMap = Record<string, string>;
  let configured = $state<Record<string, boolean>>({});
  let values = $state<Record<KeyName, string>>({AZURE_SPEECH_KEY:'', AZURE_SPEECH_REGION:'', AZURE_SPEECH_ENDPOINT:'', TYPESAFE_API_KEY:'', OPENAI_API_KEY:'', TYPECAST_API_KEY:''});
  let provider = $state('');
  let sttProvider = $state('');
  let azureSttMode = $state('continuous');
  let endpointAtLoad = $state('');
  let voiceIds = $state<VoiceMap>({});
  let voiceIdsAtLoad = $state<VoiceMap>({});
  let defaultVoiceIds = $state<VoiceMap>({});
  let voiceAliases = $state<VoiceMap>({});
  let voiceStatus = $state<Record<string, string>>({});
  let voiceMappingStatus = $state<Record<string, string>>({});
  let invalidVoiceMapping = $state(false);
  let voiceDirty = $state(false);
  const voiceGroups = [
    { title: '남성 음성', base: ['M01', 'M02', 'M03'], extra: ['M04', 'M05'] },
    { title: '여성 음성', base: ['W01', 'W02', 'W03'], extra: ['W04', 'W05'] }
  ];
  const otherAzureAliases = ['ko-KR-JiMinNeural', 'ko-KR-SeoHyeonNeural'];
  const voiceStatusLabels: Record<string, string> = {
    typecast_configured: 'Typecast 등록됨', api_key_missing: 'Azure 대체 · 키 미등록',
    voice_mapping_missing: 'Azure 대체 · 음성 미등록', invalid_voice_mapping: 'Azure 대체 · 매핑 오류'
  };
  const mappingStatusLabels: Record<string, string> = {
    verified: '검증된 기본 프로필', voice_unverified: '성별·모델 지원 여부 미확인',
    voice_gender_mismatch: '성별 불일치 · 대체 음성 사용'
  };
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
    {name:'AZURE_SPEECH_ENDPOINT',title:'Azure Speech endpoint',description:'fast 모드에서 필요한 HTTPS Speech 리소스 주소입니다. continuous 모드에서는 생략할 수 있습니다.',secret:false,optional:true},
    {name:'TYPESAFE_API_KEY',title:'TypeSafe Jev 키',description:'발표 중 발화 구간 평가에 사용합니다.',secret:true},
    {name:'OPENAI_API_KEY',title:'OpenAI 키',description:'발표 후 GPT 종합 피드백과 질문 생성에 사용합니다.',secret:true},
    {name:'TYPECAST_API_KEY',title:'Typecast 키',description:'Q&A 질문 음성 합성에 사용합니다.',secret:true,optional:true}
  ];
  async function load() {
    try {
      const response = await fetch(`${API_BASE}/odi/db/operator/secrets`, {credentials:'include',cache:'no-store'});
      if (response.status === 428) { status='locked'; return; }
      if (response.status === 401 || response.status === 403) { status='denied'; return; }
      if (!response.ok) throw new Error();
      const data = await response.json();
      configured=data.configured; values.AZURE_SPEECH_REGION=data.region || ''; provider=data.evaluation_provider; selectedProvider=provider === 'jev' ? 'jev' : 'gpt'; sttProvider=data.stt_provider; regionAtLoad=data.region || '';
      values.AZURE_SPEECH_ENDPOINT=data.azure_endpoint || ''; endpointAtLoad=values.AZURE_SPEECH_ENDPOINT; azureSttMode=data.azure_stt_mode || 'continuous';
      voiceIds={...data.voice_ids}; voiceIdsAtLoad={...data.voice_ids}; defaultVoiceIds={...data.default_voice_ids}; voiceAliases={...data.voice_aliases}; voiceStatus={...data.voice_status}; voiceMappingStatus={...data.voice_mapping_status}; invalidVoiceMapping=Boolean(data.invalid_voice_mapping); voiceDirty=false; status='ready';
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
  function normalizedVoiceIds(mapping: VoiceMap): VoiceMap {
    return Object.fromEntries(Object.entries(mapping).map(([profile, voice]) => [profile, voice.trim()]).filter(([,voice]) => voice).sort(([first],[second])=>first.localeCompare(second)));
  }
  function fillDefaultVoices() {
    voiceIds={...defaultVoiceIds, ...Object.fromEntries(Object.entries(voiceIds).filter(([,voice])=>voice.trim()))};
    voiceDirty=true;
  }
  function knownGender(profile: string) {
    const alias = voiceAliases[profile] || profile;
    return alias === 'ko-KR-InJoonNeural' || alias === 'ko-KR-BongJinNeural' || alias === 'ko-KR-GookMinNeural' ? 'male' : 'female';
  }
  async function save() {
    const changed = Object.fromEntries(Object.entries(values).filter(([key,value]) => key === 'AZURE_SPEECH_ENDPOINT' ? value.trim() !== endpointAtLoad : value.trim() && (key !== 'AZURE_SPEECH_REGION' || value.trim() !== regionAtLoad)));
    const mapping = normalizedVoiceIds(voiceIds);
    if (voiceDirty && (invalidVoiceMapping || JSON.stringify(mapping) !== JSON.stringify(normalizedVoiceIds(voiceIdsAtLoad)))) {
      if (Object.values(mapping).some(voice => !/^[A-Za-z0-9_-]{1,128}$/.test(voice))) { message='Typecast 음성 ID는 영문, 숫자, 밑줄, 하이픈으로 입력해 주세요.'; return; }
      if (Object.entries(mapping).some(([profile, id]) => {
        const knownAlias = Object.keys(defaultVoiceIds).find(alias => defaultVoiceIds[alias] === id);
        return knownAlias && knownGender(knownAlias) !== knownGender(profile);
      })) { message='청중과 음성의 성별이 일치하지 않습니다.'; return; }
      changed.TYPECAST_VOICE_IDS=JSON.stringify(mapping);
    }
    if ('AZURE_SPEECH_ENDPOINT' in changed) {
      const endpoint = changed.AZURE_SPEECH_ENDPOINT.trim().replace(/\/+$/, '');
      if ((endpoint || azureSttMode === 'fast') && !/^https:\/\/[A-Za-z0-9-]+\.cognitiveservices\.azure\.com$/.test(endpoint)) { message='Azure HTTPS 리소스 endpoint를 확인해 주세요.'; return; }
      changed.AZURE_SPEECH_ENDPOINT=endpoint;
    }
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
<main class="odi-independent-typography" use:observeTypography>
  <header><a href="/odi" class="brand">Re:hear</a><span>운영 설정</span></header>
  <section>
    <h1>서비스 연결 설정</h1>
    <p class="intro">리히어가 사용하는 서비스의 키를 등록하고 변경합니다.</p>
    {#if status === 'loading'}<p>설정을 불러오는 중입니다.</p>
    {:else if status === 'denied'}<div class="notice"><strong>운영 계정 로그인이 필요합니다.</strong><p>권한이 있는 계정으로 로그인해 주세요.</p><a class="login" href="/login?next=%2Fsecret-settings">로그인하기</a></div>
    {:else if status === 'locked'}<form onsubmit={(e) => {e.preventDefault(); void unlock();}}><div class="field"><label for="operator-password">운영진 추가 비밀번호</label><p>운영 설정을 열기 위해 추가 인증이 필요합니다.</p><input id="operator-password" type="password" bind:value={password} autocomplete="current-password" /></div>{#if unlockError}<p role="alert">{unlockError}</p>{/if}<div class="actions"><span></span><button type="submit" disabled={unlocking || !password}>{unlocking ? '확인 중…' : '확인'}</button></div></form>
    {:else if status === 'error'}<div class="notice"><strong>설정을 불러오지 못했습니다.</strong><button class="secondary" onclick={load}>다시 시도</button></div>
    {:else}
      <div class="notice"><strong>키는 저장 후 다시 표시되지 않습니다.</strong><p>변경할 항목만 입력하세요. 비워 둔 API 키는 기존 값을 유지합니다.</p></div>
      <form onsubmit={(e) => {e.preventDefault(); void save();}}>
        {#each fields as field}
          <div class="field"><div class="heading"><label for={field.name}>{field.title}</label><span class:active={configured[field.name]}>{configured[field.name] ? '등록됨' : field.optional ? '선택' : '미등록'}</span></div><p>{field.description}</p><input id={field.name} type={field.secret ? 'password' : 'text'} bind:value={values[field.name]} autocomplete="off" spellcheck="false" placeholder={field.secret && configured[field.name] ? '변경할 때만 새 키를 입력하세요' : field.secret ? '키 입력' : field.name === 'AZURE_SPEECH_ENDPOINT' ? 'https://resource.cognitiveservices.azure.com' : '지역 코드 입력'} />
          {#if field.name === 'TYPESAFE_API_KEY'}<label class="provider-label" for="evaluation-provider">발화 구간 평가 방식</label><select id="evaluation-provider" bind:value={selectedProvider}><option value="jev">Jev</option><option value="gpt">GPT</option></select><p class="detail">현재 사용 중: {provider === 'jev' ? 'Jev' : 'GPT'} · 저장 후 새 요청부터 적용됩니다.</p>{/if}
          {#if field.name === 'AZURE_SPEECH_REGION'}<p class="detail">현재 기본 음성 인식: {sttProvider === 'azure' ? 'Azure Speech' : sttProvider}</p>{/if}
          {#if field.name === 'AZURE_SPEECH_ENDPOINT'}<p class="detail">현재 Azure 인식 모드: {azureSttMode}</p>{/if}</div>
        {/each}
        <div class="field voice-settings">
          <div class="heading"><h2>청중별 Typecast 음성</h2><span class:active={configured.TYPECAST_VOICE_IDS}>{configured.TYPECAST_VOICE_IDS ? '등록됨' : '미등록'}</span></div>
          <p>개별 음성 ID가 우선 적용됩니다. 비어 있으면 해당 캐릭터의 기본 음색, 같은 성별의 등록된 음색, Azure 대체 음성 순으로 사용합니다. 4~10명 규모에 맞춰 추가 캐릭터 음성을 선택적으로 등록할 수 있습니다.</p>
          <button type="button" class="secondary" onclick={fillDefaultVoices}>검증된 기본 음성 채우기</button>
          {#if invalidVoiceMapping}<p role="alert">저장된 음성 매핑의 형식이 올바르지 않습니다. 음성 ID를 다시 설정해 주세요.</p>{/if}
          {#if voiceDirty}<p class="detail">편집 중인 음성 ID는 저장 후 적용됩니다.</p>{/if}
          <div class="voice-grid">
          {#each voiceGroups as group}
          <section class="voice-group" aria-label={group.title}>
            <h3>{group.title}</h3>
            {#each group.base as actor}
              {@const alias = voiceAliases[actor]}
              {#if alias}<div class="voice-row">
                <label for={`voice-base-${actor}`}><strong>{actor}</strong> · {alias}<small>{voiceStatusLabels[voiceStatus[actor]] ?? '설정 확인 중'}</small></label>
                <input id={`voice-base-${actor}`} type="text" bind:value={voiceIds[alias]} placeholder={defaultVoiceIds[alias] || 'Typecast 음성 ID'} oninput={() => voiceDirty=true} autocomplete="off" spellcheck="false" maxlength="128" />
                {#if voiceMappingStatus[alias]}<small>{mappingStatusLabels[voiceMappingStatus[alias]]}</small>{/if}
                <label for={`voice-override-${actor}`} class="detail">{actor} 개별 음성 ID (선택)</label><input id={`voice-override-${actor}`} type="text" bind:value={voiceIds[actor]} oninput={() => voiceDirty=true} autocomplete="off" spellcheck="false" maxlength="128" placeholder="기본 음색 사용" />
                {#if voiceMappingStatus[actor]}<small>{mappingStatusLabels[voiceMappingStatus[actor]]}</small>{/if}
              </div>{/if}
            {/each}
            {#each group.extra as actor}
              <div class="voice-row"><label for={`voice-override-${actor}`}><strong>{actor}</strong> · 개별 음성 ID (선택)<small>{voiceStatusLabels[voiceStatus[actor]] ?? '설정 확인 중'}</small></label>
                <input id={`voice-override-${actor}`} type="text" bind:value={voiceIds[actor]} oninput={() => voiceDirty=true} autocomplete="off" spellcheck="false" maxlength="128" placeholder={`기본 음색 ${voiceAliases[actor] || ''}`} />
                {#if voiceMappingStatus[actor]}<small>{mappingStatusLabels[voiceMappingStatus[actor]]}</small>{/if}
              </div>
            {/each}
          </section>
          {/each}
          </div>
          <details><summary>기타 Azure 음색 별칭 (선택)</summary>
            {#each otherAzureAliases as alias}<div class="voice-row"><label for={`voice-extra-${alias}`}>{alias}</label><input id={`voice-extra-${alias}`} type="text" bind:value={voiceIds[alias]} oninput={() => voiceDirty=true} autocomplete="off" spellcheck="false" maxlength="128" placeholder="Typecast 음성 ID" /></div>{/each}
          </details>
          <p class="detail">등록 상태는 현재 저장된 키와 음성 매핑을 기준으로 표시합니다. 외부 음성 합성 실패는 서버 공급자 로그에서 확인할 수 있습니다.</p>
        </div>
        <div class="actions"><p role="status">{message}</p><button type="submit" disabled={saving}>{saving ? '저장 중…' : '변경사항 저장'}</button></div>
      </form>
    {/if}
  </section>
</main>
<style>
  .voice-settings h2 { margin: 0; font-size: var(--odi-font-17,17px); }
  .voice-grid { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: 14px; margin-top: 16px; }
  .voice-group { min-width: 0; padding: 0; margin: 0; display: grid; align-content: start; gap: 12px; }
  .voice-group h3 { margin: 0; font-size: var(--odi-font-15,15px); color: #353d75; }
  .voice-row { min-width: 0; display: grid; gap: 6px; padding: 12px; border: 1px solid #e4e6ef; border-radius: 8px; }
  .voice-row label { font-size: var(--odi-font-13,13px); color: #454c60; overflow-wrap: anywhere; }
  .voice-row small { display: block; margin-top: 4px; color: #626b7d; }
  .voice-row input { min-width: 0; font-size: var(--odi-font-13,13px); }
  .voice-settings details { margin-top: 16px; }
  .voice-settings details .voice-row { margin-top: 8px; }
  @media (max-width: 650px) { .voice-grid { grid-template-columns: minmax(0,1fr); } }
  :global(body){margin:0;background:#f6f7fb;color:#141832;font-family:Pretendard,'Noto Sans KR',sans-serif}main{min-height:100vh}header{height:64px;display:flex;align-items:center;gap:16px;padding:0 max(24px,calc((100% - 880px)/2));background:#090c36;color:#c5c9f4;font-size:var(--odi-font-14,14px)}.brand{font-size:var(--odi-font-22,22px);font-weight:700;color:#fff;text-decoration:none}section{max-width:760px;margin:0 auto;padding:48px 24px 80px}h1{font-size:var(--odi-font-30,30px);margin:0 0 8px}.intro{color:#626b7d;margin:0 0 28px}.notice{background:#eeefff;border-radius:12px;padding:18px 20px;color:#353d75;margin-bottom:24px}.notice p{margin:6px 0 0;line-height:1.5}form{background:white;border:1px solid #e4e6ef;border-radius:16px;padding:8px 24px}.field{padding:22px 0;border-bottom:1px solid #e9eaf0}.heading{display:flex;align-items:center;justify-content:space-between;gap:10px}.heading label{font-weight:700;font-size:var(--odi-font-17,17px)}.heading span{font-size:var(--odi-font-12,12px);color:#737b8c;background:#f0f1f4;border-radius:20px;padding:5px 9px}.heading span.active{color:#3158bd;background:#eaf0ff}.field p{font-size:var(--odi-font-14,14px);color:#6b7282;margin:7px 0 12px;line-height:1.5}.field .detail{margin:8px 0 0;font-size:var(--odi-font-13,13px)}input{box-sizing:border-box;width:100%;height:46px;border:1px solid #cfd5e2;border-radius:8px;padding:0 12px;font-size:var(--odi-font-15,15px);color:#20243a}select{width:100%;height:46px;border:1px solid #cfd5e2;border-radius:8px;padding:0 12px;background:#fff;font-size:var(--odi-font-15,15px);color:#20243a}.provider-label{display:block;margin:16px 0 8px;font-size:var(--odi-font-14,14px);font-weight:600}input:focus,select:focus{outline:2px solid #807dfe;outline-offset:1px}.actions{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:20px 0}.actions p{margin:0;font-size:var(--odi-font-14,14px);color:#454c60}button,.login{border:0;border-radius:8px;background:#3532db;color:white;padding:13px 22px;font-size:var(--odi-font-15,15px);font-weight:700;white-space:nowrap;cursor:pointer;text-decoration:none}button:disabled{opacity:.5}.secondary{margin-top:16px}.login{display:inline-block;margin-top:16px}@media(max-width:550px){section{padding:32px 16px 60px}form{padding:4px 16px}.actions{align-items:stretch;flex-direction:column}.actions button{width:100%}}
  main {
    --settings-gutter: clamp(20px, 3vw, 51px);
    padding-inline: var(--settings-gutter);
    background: linear-gradient(to right, #fff var(--settings-gutter), #f6f7fb var(--settings-gutter) calc(100% - var(--settings-gutter)), #fff calc(100% - var(--settings-gutter)));
  }
  @media (min-width: 901px) { main { --settings-gutter: 5%; } }
  @media (max-width: 900px) { section { padding-inline: 0; } }
</style>
