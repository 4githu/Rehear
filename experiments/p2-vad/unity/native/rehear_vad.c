#include "onnxruntime_c_api.h"

#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    const OrtApi *api;
    OrtEnv *env;
    OrtSession *session;
    OrtValue *inputs[3];
    float audio[576];
    float state[256];
    int64_t rate;
} Vad;

static int ok(const OrtApi *api, OrtStatus *status)
{
    if (!status) return 1;
    api->ReleaseStatus(status);
    return 0;
}

void rehear_vad_destroy(Vad *vad)
{
    if (!vad) return;
    for (int i = 0; i < 3; ++i) if (vad->inputs[i]) vad->api->ReleaseValue(vad->inputs[i]);
    if (vad->session) vad->api->ReleaseSession(vad->session);
    if (vad->env) vad->api->ReleaseEnv(vad->env);
    free(vad);
}

Vad *rehear_vad_create(const void *model, size_t size)
{
    const OrtApi *api = OrtGetApiBase()->GetApi(ORT_API_VERSION);
    if (!model || !size || !api) return NULL;
    Vad *vad = calloc(1, sizeof(*vad));
    if (!vad) return NULL;
    vad->api = api;
    vad->rate = 16000;
    OrtSessionOptions *options = NULL;
    OrtMemoryInfo *memory = NULL;
    const int64_t input_shape[] = {1, 576};
    const int64_t state_shape[] = {2, 1, 128};
    const int success =
        ok(api, api->CreateEnv(ORT_LOGGING_LEVEL_ERROR, "rehear_vad", &vad->env)) &&
        ok(api, api->DisableTelemetryEvents(vad->env)) &&
        ok(api, api->CreateSessionOptions(&options)) &&
        ok(api, api->SetIntraOpNumThreads(options, 1)) &&
        ok(api, api->SetInterOpNumThreads(options, 1)) &&
        ok(api, api->CreateSessionFromArray(vad->env, model, size, options, &vad->session)) &&
        ok(api, api->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &memory)) &&
        ok(api, api->CreateTensorWithDataAsOrtValue(memory, vad->audio, sizeof(vad->audio), input_shape, 2,
            ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &vad->inputs[0])) &&
        ok(api, api->CreateTensorWithDataAsOrtValue(memory, vad->state, sizeof(vad->state), state_shape, 3,
            ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &vad->inputs[1])) &&
        ok(api, api->CreateTensorWithDataAsOrtValue(memory, &vad->rate, sizeof(vad->rate), NULL, 0,
            ONNX_TENSOR_ELEMENT_DATA_TYPE_INT64, &vad->inputs[2]));
    if (memory) api->ReleaseMemoryInfo(memory);
    if (options) api->ReleaseSessionOptions(options);
    if (!success) {
        rehear_vad_destroy(vad);
        return NULL;
    }
    return vad;
}

void rehear_vad_reset(Vad *vad)
{
    memset(vad->audio, 0, sizeof(vad->audio));
    memset(vad->state, 0, sizeof(vad->state));
}

float rehear_vad_score(Vad *vad, const float frame[512])
{
    static const char *input_names[] = {"input", "state", "sr"};
    static const char *output_names[] = {"output", "stateN"};
    OrtValue *outputs[2] = {NULL, NULL};
    memcpy(vad->audio + 64, frame, 512 * sizeof(float));
    const OrtApi *api = vad->api;
    float score = -1;
    void *value = NULL, *state = NULL;
    if (ok(api, api->Run(vad->session, NULL, input_names, (const OrtValue *const *)vad->inputs, 3,
                         output_names, 2, outputs)) &&
        ok(api, api->GetTensorMutableData(outputs[0], &value)) &&
        ok(api, api->GetTensorMutableData(outputs[1], &state))) {
        score = *(const float *)value;
        memcpy(vad->state, state, sizeof(vad->state));
        memcpy(vad->audio, frame + 512 - 64, 64 * sizeof(float));
    }
    for (int i = 0; i < 2; ++i) if (outputs[i]) api->ReleaseValue(outputs[i]);
    return score;
}
