#include <CoreGraphics/CoreGraphics.h>
#include <CoreText/CoreText.h>
#include <errno.h>
#include <math.h>
#include <signal.h>
#include <spawn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
#include <webgpu/webgpu.h>
#include <webgpu/wgpu.h>

extern char **environ;

// Frames in flight. Each slot owns its clock, bind groups and readback buffer.
#define SLOTS 3
#define FORMAT WGPUTextureFormat_RGBA8Unorm

typedef struct {
    WGPUBuffer clock, readback;
    WGPUBindGroup backdrop, compute, points, text, finish;
    int mapped;
} Slot;

static struct {
    WGPUInstance instance;
    WGPUAdapter adapter;
    WGPUDevice device;
    WGPUQueue queue;
    WGPUTexture output, scene, atlas;
    WGPUTextureView view, scene_view, atlas_view;
    WGPUSampler sampler;
    WGPUBuffer storage;
    WGPURenderPipeline backdrop, points, text, finish;
    WGPUComputePipeline compute;
    Slot slot[SLOTS];
    uint32_t width, height, pitch, particles, text_layers;
    int post, failed, head, pending;
    pid_t child;
    int pipe;
    uint8_t *tight;
} g;

static WGPUStringView sv(const char *s) { return (WGPUStringView){s, WGPU_STRLEN}; }

static void fail(const char *what, WGPUStringView message) {
    if (!g.failed)
        fprintf(stderr, "webgpu: %s: %.*s\n", what, (int)message.length, message.data ? message.data : "");
    g.failed = 1;
}

static void on_error(WGPUDevice const *device, WGPUErrorType type, WGPUStringView message, void *a, void *b) {
    (void)device, (void)type, (void)a, (void)b;
    fail("validation failed", message);
}

static void on_adapter(WGPURequestAdapterStatus status, WGPUAdapter adapter, WGPUStringView message, void *a, void *b) {
    (void)b;
    if (status == WGPURequestAdapterStatus_Success) g.adapter = adapter;
    else fail("WebGPU required, no adapter", message);
    *(int *)a = 1;
}

static void on_device(WGPURequestDeviceStatus status, WGPUDevice device, WGPUStringView message, void *a, void *b) {
    (void)b;
    if (status == WGPURequestDeviceStatus_Success) g.device = device;
    else fail("WebGPU required, no device", message);
    *(int *)a = 1;
}

static void on_map(WGPUMapAsyncStatus status, WGPUStringView message, void *a, void *b) {
    (void)b;
    if (status != WGPUMapAsyncStatus_Success) fail("readback failed", message);
    *(int *)a = 1;
}

static int open_device(char *info, size_t info_len) {
    WGPUInstanceExtras extras = {
        .chain = {.sType = (WGPUSType)WGPUSType_InstanceExtras},
        .backends = WGPUInstanceBackend_Metal,
    };
    g.instance = wgpuCreateInstance(&(WGPUInstanceDescriptor){.nextInChain = &extras.chain});
    if (!g.instance) return fail("WebGPU required", sv("no instance")), 1;
    int done = 0;
    wgpuInstanceRequestAdapter(g.instance,
        &(WGPURequestAdapterOptions){.powerPreference = WGPUPowerPreference_HighPerformance},
        (WGPURequestAdapterCallbackInfo){.mode = WGPUCallbackMode_AllowProcessEvents, .callback = on_adapter, .userdata1 = &done});
    while (!done) wgpuInstanceProcessEvents(g.instance);
    if (!g.adapter) return 1;
    WGPUDeviceDescriptor descriptor = {.uncapturedErrorCallbackInfo = {.callback = on_error}};
    done = 0;
    wgpuAdapterRequestDevice(g.adapter, &descriptor,
        (WGPURequestDeviceCallbackInfo){.mode = WGPUCallbackMode_AllowProcessEvents, .callback = on_device, .userdata1 = &done});
    while (!done) wgpuInstanceProcessEvents(g.instance);
    if (!g.device) return 1;
    g.queue = wgpuDeviceGetQueue(g.device);
    WGPUAdapterInfo about = {0};
    wgpuAdapterGetInfo(g.adapter, &about);
    if (about.backendType != WGPUBackendType_Metal) return fail("WebGPU required", sv("adapter is not Metal")), 1;
    snprintf(info, info_len, "%.*s", (int)about.device.length, about.device.data);
    wgpuAdapterInfoFreeMembers(about);
    return 0;
}

static WGPURenderPipeline render_pipeline(WGPUShaderModule module, const char *vertex, const char *fragment,
                                          const WGPUBlendState *blend) {
    WGPUColorTargetState target = {.format = FORMAT, .blend = blend, .writeMask = WGPUColorWriteMask_All};
    WGPUFragmentState frag = {.module = module, .entryPoint = sv(fragment), .targetCount = 1, .targets = &target};
    return wgpuDeviceCreateRenderPipeline(g.device, &(WGPURenderPipelineDescriptor){
        .vertex = {.module = module, .entryPoint = sv(vertex)},
        .primitive = {.topology = WGPUPrimitiveTopology_TriangleList},
        .multisample = {.count = 1, .mask = 0xFFFFFFFF},
        .fragment = &frag,
    });
}

static WGPUBindGroup bind(WGPUBindGroupLayout layout, const WGPUBindGroupEntry *entries, size_t count) {
    WGPUBindGroup group = wgpuDeviceCreateBindGroup(g.device,
        &(WGPUBindGroupDescriptor){.layout = layout, .entryCount = count, .entries = entries});
    wgpuBindGroupLayoutRelease(layout);
    return group;
}

static WGPUTexture texture(uint32_t w, uint32_t h, WGPUTextureFormat format, WGPUTextureUsage usage) {
    return wgpuDeviceCreateTexture(g.device, &(WGPUTextureDescriptor){
        .usage = usage, .dimension = WGPUTextureDimension_2D, .size = {w, h, 1},
        .format = format, .mipLevelCount = 1, .sampleCount = 1,
    });
}

// Compiles the shader and builds only the passes the program asks for.
int32_t pg_start(const uint8_t *wgsl, size_t wgsl_len, const uint8_t *atlas, size_t atlas_len,
                 uint32_t atlas_w, uint32_t atlas_h, uint32_t width, uint32_t height,
                 uint32_t particles, uint32_t text_layers, uint32_t post,
                 uint8_t *info, size_t info_len) {
    if (open_device((char *)info, info_len)) return 1;
    WGPULimits limits = {0};
    wgpuDeviceGetLimits(g.device, &limits);
    if (width > limits.maxTextureDimension2D || height > limits.maxTextureDimension2D)
        return fail("frame too large", sv("exceeds maxTextureDimension2D")), 1;
    g.width = width, g.height = height, g.particles = particles, g.text_layers = text_layers, g.post = post != 0;
    g.pitch = (width * 4 + 255) & ~255u;
    g.tight = malloc((size_t)width * 4 * height);
    if (!g.tight) return fail("out of memory", sv("frame buffer")), 1;

    WGPUShaderSourceWGSL source = {.chain = {.sType = WGPUSType_ShaderSourceWGSL},
                                   .code = {(const char *)wgsl, wgsl_len}};
    WGPUShaderModule module = wgpuDeviceCreateShaderModule(g.device,
        &(WGPUShaderModuleDescriptor){.nextInChain = &source.chain});
    if (g.failed) return 1;

    g.output = texture(width, height, FORMAT, WGPUTextureUsage_RenderAttachment | WGPUTextureUsage_CopySrc);
    g.view = wgpuTextureCreateView(g.output, NULL);
    g.scene_view = g.view;
    if (g.post) {
        g.scene = texture(width, height, FORMAT, WGPUTextureUsage_RenderAttachment | WGPUTextureUsage_TextureBinding);
        g.scene_view = wgpuTextureCreateView(g.scene, NULL);
    }
    g.sampler = wgpuDeviceCreateSampler(g.device, &(WGPUSamplerDescriptor){
        .addressModeU = WGPUAddressMode_ClampToEdge, .addressModeV = WGPUAddressMode_ClampToEdge,
        .addressModeW = WGPUAddressMode_ClampToEdge, .magFilter = WGPUFilterMode_Linear,
        .minFilter = WGPUFilterMode_Linear, .mipmapFilter = WGPUMipmapFilterMode_Nearest,
        .lodMaxClamp = 32, .maxAnisotropy = 1,
    });

    g.backdrop = render_pipeline(module, "fullscreen", "backdrop", NULL);
    if (particles) {
        g.storage = wgpuDeviceCreateBuffer(g.device,
            &(WGPUBufferDescriptor){.size = (uint64_t)particles * 32, .usage = WGPUBufferUsage_Storage});
        g.compute = wgpuDeviceCreateComputePipeline(g.device, &(WGPUComputePipelineDescriptor){
            .compute = {.module = module, .entryPoint = sv("particles")}});
        WGPUBlendState add = {
            .color = {WGPUBlendOperation_Add, WGPUBlendFactor_One, WGPUBlendFactor_One},
            .alpha = {WGPUBlendOperation_Add, WGPUBlendFactor_One, WGPUBlendFactor_One},
        };
        g.points = render_pipeline(module, "point_vertex", "point_fragment", &add);
    }
    if (text_layers) {
        if (atlas_len != (size_t)atlas_w * atlas_h) return fail("atlas", sv("size does not match its manifest")), 1;
        if (atlas_w > limits.maxTextureDimension2D || atlas_h > limits.maxTextureDimension2D)
            return fail("atlas", sv("exceeds maxTextureDimension2D")), 1;
        g.atlas = texture(atlas_w, atlas_h, WGPUTextureFormat_R8Unorm,
                          WGPUTextureUsage_TextureBinding | WGPUTextureUsage_CopyDst);
        wgpuQueueWriteTexture(g.queue, &(WGPUTexelCopyTextureInfo){.texture = g.atlas, .aspect = WGPUTextureAspect_All},
                              atlas, atlas_len, &(WGPUTexelCopyBufferLayout){0, atlas_w, atlas_h},
                              &(WGPUExtent3D){atlas_w, atlas_h, 1});
        g.atlas_view = wgpuTextureCreateView(g.atlas, NULL);
        WGPUBlendState over = {
            .color = {WGPUBlendOperation_Add, WGPUBlendFactor_SrcAlpha, WGPUBlendFactor_OneMinusSrcAlpha},
            .alpha = {WGPUBlendOperation_Add, WGPUBlendFactor_One, WGPUBlendFactor_OneMinusSrcAlpha},
        };
        g.text = render_pipeline(module, "text_vertex", "text_fragment", &over);
    }
    if (g.post) g.finish = render_pipeline(module, "fullscreen", "finish", NULL);
    wgpuShaderModuleRelease(module);
    if (g.failed) return 1;

    for (int i = 0; i < SLOTS && !g.failed; i++) {
        Slot *s = &g.slot[i];
        s->clock = wgpuDeviceCreateBuffer(g.device,
            &(WGPUBufferDescriptor){.size = 16, .usage = WGPUBufferUsage_Uniform | WGPUBufferUsage_CopyDst});
        s->readback = wgpuDeviceCreateBuffer(g.device, &(WGPUBufferDescriptor){
            .size = (uint64_t)g.pitch * height, .usage = WGPUBufferUsage_CopyDst | WGPUBufferUsage_MapRead});
        WGPUBindGroupEntry clock = {.binding = 0, .buffer = s->clock, .size = 16};
        s->backdrop = bind(wgpuRenderPipelineGetBindGroupLayout(g.backdrop, 0), &clock, 1);
        if (particles) {
            WGPUBindGroupEntry generate[] = {clock, {.binding = 1, .buffer = g.storage, .size = (uint64_t)particles * 32}};
            WGPUBindGroupEntry read = {.binding = 2, .buffer = g.storage, .size = (uint64_t)particles * 32};
            s->compute = bind(wgpuComputePipelineGetBindGroupLayout(g.compute, 0), generate, 2);
            s->points = bind(wgpuRenderPipelineGetBindGroupLayout(g.points, 0), &read, 1);
        }
        if (text_layers) {
            WGPUBindGroupEntry entries[] = {clock, {.binding = 3, .textureView = g.atlas_view},
                                            {.binding = 4, .sampler = g.sampler}};
            s->text = bind(wgpuRenderPipelineGetBindGroupLayout(g.text, 0), entries, 3);
        }
        if (g.post) {
            WGPUBindGroupEntry entries[] = {clock, {.binding = 4, .sampler = g.sampler},
                                            {.binding = 5, .textureView = g.scene_view}};
            s->finish = bind(wgpuRenderPipelineGetBindGroupLayout(g.finish, 0), entries, 3);
        }
    }
    return g.failed;
}

// argv is NUL-terminated strings laid end to end.
int32_t pg_encoder(const uint8_t *packed, size_t len) {
    char *argv[96];
    size_t n = 0;
    for (size_t i = 0; i < len && n < 95; i += strlen((const char *)packed + i) + 1) argv[n++] = (char *)packed + i;
    argv[n] = NULL;
    int fd[2];
    if (pipe(fd)) return fail("pipe", sv(strerror(errno))), 1;
    signal(SIGPIPE, SIG_IGN);
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_adddup2(&actions, fd[0], 0);
    posix_spawn_file_actions_addclose(&actions, fd[0]);
    posix_spawn_file_actions_addclose(&actions, fd[1]);
    int rc = posix_spawnp(&g.child, argv[0], &actions, NULL, argv, environ);
    posix_spawn_file_actions_destroy(&actions);
    close(fd[0]);
    if (rc) return close(fd[1]), fail("cannot start ffmpeg", sv(strerror(rc))), 1;
    g.pipe = fd[1];
    return 0;
}

static void pass(WGPUCommandEncoder cmd, WGPUTextureView view, Slot *s, int finishing) {
    WGPURenderPassColorAttachment color = {
        .view = view, .depthSlice = WGPU_DEPTH_SLICE_UNDEFINED,
        .loadOp = WGPULoadOp_Clear, .storeOp = WGPUStoreOp_Store, .clearValue = {0, 0, 0, 1},
    };
    WGPURenderPassEncoder render = wgpuCommandEncoderBeginRenderPass(cmd,
        &(WGPURenderPassDescriptor){.colorAttachmentCount = 1, .colorAttachments = &color});
    wgpuRenderPassEncoderSetPipeline(render, finishing ? g.finish : g.backdrop);
    wgpuRenderPassEncoderSetBindGroup(render, 0, finishing ? s->finish : s->backdrop, 0, NULL);
    wgpuRenderPassEncoderDraw(render, 3, 1, 0, 0);
    if (!finishing && g.particles) {
        wgpuRenderPassEncoderSetPipeline(render, g.points);
        wgpuRenderPassEncoderSetBindGroup(render, 0, s->points, 0, NULL);
        wgpuRenderPassEncoderDraw(render, 6, g.particles, 0, 0);
    }
    if (!finishing && g.text_layers) {
        wgpuRenderPassEncoderSetPipeline(render, g.text);
        wgpuRenderPassEncoderSetBindGroup(render, 0, s->text, 0, NULL);
        wgpuRenderPassEncoderDraw(render, 6, g.text_layers, 0, 0);
    }
    wgpuRenderPassEncoderEnd(render);
    wgpuRenderPassEncoderRelease(render);
}

// Writes the oldest in-flight frame to the encoder.
static int drain(void) {
    Slot *s = &g.slot[g.head];
    while (!s->mapped && !g.failed) wgpuDevicePoll(g.device, 1, NULL);
    if (g.failed) return 1;
    const uint8_t *data = wgpuBufferGetConstMappedRange(s->readback, 0, (size_t)g.pitch * g.height);
    if (!data) return fail("readback failed", sv("no mapped range")), 1;
    size_t row = (size_t)g.width * 4, size = row * g.height;
    for (uint32_t y = 0; y < g.height; y++) memcpy(g.tight + y * row, data + (size_t)y * g.pitch, row);
    wgpuBufferUnmap(s->readback);
    for (size_t at = 0; at < size;) {
        ssize_t n = write(g.pipe, g.tight + at, size - at);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return fail("encoder stopped accepting frames", sv(strerror(errno))), 1;
        at += (size_t)n;
    }
    g.head = (g.head + 1) % SLOTS;
    g.pending--;
    return 0;
}

int32_t pg_frame(float time) {
    if (g.pending == SLOTS && drain()) return 1;
    Slot *s = &g.slot[(g.head + g.pending) % SLOTS];
    float clock[4] = {time, 0, 0, 0};
    wgpuQueueWriteBuffer(g.queue, s->clock, 0, clock, sizeof clock);
    WGPUCommandEncoder cmd = wgpuDeviceCreateCommandEncoder(g.device, NULL);
    if (g.particles) {
        WGPUComputePassEncoder compute = wgpuCommandEncoderBeginComputePass(cmd, NULL);
        wgpuComputePassEncoderSetPipeline(compute, g.compute);
        wgpuComputePassEncoderSetBindGroup(compute, 0, s->compute, 0, NULL);
        wgpuComputePassEncoderDispatchWorkgroups(compute, (g.particles + 63) / 64, 1, 1);
        wgpuComputePassEncoderEnd(compute);
        wgpuComputePassEncoderRelease(compute);
    }
    pass(cmd, g.scene_view, s, 0);
    if (g.post) pass(cmd, g.view, s, 1);
    wgpuCommandEncoderCopyTextureToBuffer(cmd,
        &(WGPUTexelCopyTextureInfo){.texture = g.output, .aspect = WGPUTextureAspect_All},
        &(WGPUTexelCopyBufferInfo){.layout = {0, g.pitch, g.height}, .buffer = s->readback},
        &(WGPUExtent3D){g.width, g.height, 1});
    WGPUCommandBuffer commands = wgpuCommandEncoderFinish(cmd, NULL);
    wgpuCommandEncoderRelease(cmd);
    if (g.failed) return 1;
    wgpuQueueSubmit(g.queue, 1, &commands);
    wgpuCommandBufferRelease(commands);
    s->mapped = 0;
    wgpuBufferMapAsync(s->readback, WGPUMapMode_Read, 0, (size_t)g.pitch * g.height,
        (WGPUBufferMapCallbackInfo){.mode = WGPUCallbackMode_AllowProcessEvents, .callback = on_map, .userdata1 = &s->mapped});
    g.pending++;
    return g.failed;
}

// Flushes the ring, closes the encoder and returns its status.
int32_t pg_finish(void) {
    while (g.pending && !g.failed)
        if (drain()) break;
    if (g.pipe) close(g.pipe);
    int status = 0;
    if (g.child && (waitpid(g.child, &status, 0) < 0 || !WIFEXITED(status) || WEXITSTATUS(status)))
        fail("ffmpeg failed", sv("see its message above"));
    return g.failed;
}

static CTFontRef open_font(const uint8_t *name, size_t name_len, uint32_t from_file, double size) {
    CFStringRef text = CFStringCreateWithBytes(NULL, name, (CFIndex)name_len, kCFStringEncodingUTF8, false);
    if (!text) return NULL;
    CTFontRef font = NULL;
    if (from_file) {
        CFURLRef url = CFURLCreateWithFileSystemPath(NULL, text, kCFURLPOSIXPathStyle, false);
        CFArrayRef all = url ? CTFontManagerCreateFontDescriptorsFromURL(url) : NULL;
        if (all && CFArrayGetCount(all))
            font = CTFontCreateWithFontDescriptor(CFArrayGetValueAtIndex(all, 0), size, NULL);
        if (all) CFRelease(all);
        if (url) CFRelease(url);
    } else {
        font = CTFontCreateWithName(text, size, NULL);
    }
    CFRelease(text);
    return font;
}

static CTLineRef make_line(CTFontRef font, const uint8_t *text, size_t len) {
    CFStringRef string = CFStringCreateWithBytes(NULL, text, (CFIndex)len, kCFStringEncodingUTF8, false);
    if (!string) return NULL;
    const void *keys[] = {kCTFontAttributeName, kCTForegroundColorFromContextAttributeName};
    const void *values[] = {font, kCFBooleanTrue};
    CFDictionaryRef attributes = CFDictionaryCreate(NULL, keys, values, 2,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    CFAttributedStringRef styled = CFAttributedStringCreate(NULL, string, attributes);
    CTLineRef line = CTLineCreateWithAttributedString(styled);
    CFRelease(styled);
    CFRelease(attributes);
    CFRelease(string);
    return line;
}

// out = left, top, width, height of the ink, measured from the pen at the ascender line.
int32_t pg_text_bounds(const uint8_t *name, size_t name_len, uint32_t from_file, double size,
                       const uint8_t *text, size_t text_len, int32_t *out, size_t out_len) {
    CTFontRef font = open_font(name, name_len, from_file, size);
    if (!font || out_len < 4) return 1;
    CTLineRef line = make_line(font, text, text_len);
    if (!line) return CFRelease(font), 1;
    CGRect ink = CTLineGetBoundsWithOptions(line, kCTLineBoundsUseGlyphPathBounds);
    if (CGRectIsNull(ink)) ink = CGRectZero;
    double ascent = CTFontGetAscent(font);
    out[0] = (int32_t)floor(CGRectGetMinX(ink));
    out[1] = (int32_t)floor(ascent - CGRectGetMaxY(ink));
    out[2] = (int32_t)ceil(CGRectGetMaxX(ink)) - out[0];
    out[3] = (int32_t)ceil(ascent - CGRectGetMinY(ink)) - out[1];
    CFRelease(line);
    CFRelease(font);
    return 0;
}

int32_t pg_text_draw(const uint8_t *name, size_t name_len, uint32_t from_file, double size,
                     const uint8_t *text, size_t text_len, uint8_t *atlas, size_t atlas_len,
                     uint32_t atlas_w, uint32_t atlas_h, int32_t pen_x, int32_t pen_top) {
    if (atlas_len != (size_t)atlas_w * atlas_h) return 1;
    CTFontRef font = open_font(name, name_len, from_file, size);
    if (!font) return 1;
    CTLineRef line = make_line(font, text, text_len);
    CGColorSpaceRef gray = CGColorSpaceCreateDeviceGray();
    CGContextRef pen = CGBitmapContextCreate(atlas, atlas_w, atlas_h, 8, atlas_w, gray, (CGBitmapInfo)kCGImageAlphaNone);
    CGColorSpaceRelease(gray);
    int ok = line && pen;
    if (ok) {
        CGContextSetShouldSmoothFonts(pen, false);
        CGContextSetGrayFillColor(pen, 1, 1);
        CGContextSetTextPosition(pen, pen_x, (double)atlas_h - pen_top - CTFontGetAscent(font));
        CTLineDraw(line, pen);
    }
    if (pen) CGContextRelease(pen);
    if (line) CFRelease(line);
    CFRelease(font);
    return !ok;
}
