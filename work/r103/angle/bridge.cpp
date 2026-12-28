// Only the application-private dispatch table needs an exported symbol.
#include "libGLESv2/entry_points_egl_autogen.h"
extern "C" __attribute__((visibility("default")))
__eglMustCastToProperFunctionPointerType ds2_angle_proc(const char *name)
{
    return EGL_GetProcAddress(name);
}
