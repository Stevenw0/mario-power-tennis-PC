#include <stdlib.h>
static inline int test_setenv(const char *n,const char *v,int overwrite) { return !overwrite && getenv(n) ? 0 : _putenv_s(n,v); }
#define setenv test_setenv
