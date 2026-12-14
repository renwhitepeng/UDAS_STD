#include "udas_platform_security.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    bool encrypted, authenticated, bonded, principal_authenticated, credential_valid;
    bool fail_read;
    uint32_t generation;
    const char *principal;
    unsigned authorize_calls;
    bool allow;
    bool bump_generation_on_principal;
} fixture_t;

static bool read_encrypted(void *u, uint16_t h, bool *v) {
    fixture_t *f=(fixture_t*)u; (void)h; if(f->fail_read)return false; *v=f->encrypted; return true;
}
static bool read_authenticated(void *u, uint16_t h, bool *v) {
    fixture_t *f=(fixture_t*)u; (void)h; if(f->fail_read)return false; *v=f->authenticated; return true;
}
static bool read_bonded(void *u, uint16_t h, bool *v) {
    fixture_t *f=(fixture_t*)u; (void)h; if(f->fail_read)return false; *v=f->bonded; return true;
}
static bool read_principal(void *u, uint16_t h, const char **id, bool *a, bool *c) {
    fixture_t *f=(fixture_t*)u; (void)h; if(f->fail_read)return false;
    *id=f->principal; *a=f->principal_authenticated; *c=f->credential_valid;
    if (f->bump_generation_on_principal) f->generation++;
    return true;
}
static bool read_generation(void *u, uint16_t h, uint32_t *g) {
    fixture_t *f=(fixture_t*)u; (void)h; if(f->fail_read)return false; *g=f->generation; return true;
}
static bool generation_current(void *u, uint16_t h, uint32_t g) {
    fixture_t *f=(fixture_t*)u; (void)h; return g == f->generation;
}
static bool authorize(void *u, const char *id, uint16_t h, uint32_t g, uint8_t action) {
    fixture_t *f=(fixture_t*)u; (void)h; (void)g; (void)action;
    f->authorize_calls++; return id != NULL && f->allow && g == f->generation;
}
static udas_platform_security_source_t source_for(fixture_t *f) {
    udas_platform_security_source_t s={read_encrypted,read_authenticated,read_bonded,
        read_principal,read_generation,f}; return s;
}
static udas_application_authorizer_t authorizer_for(fixture_t *f) {
    udas_application_authorizer_t a={generation_current,authorize,f}; return a;
}

int main(void) {
    fixture_t f={true,true,true,true,true,false,7U,"device-owner",0U,true,false};
    udas_platform_security_source_t source=source_for(&f);
    udas_application_authorizer_t authorizer=authorizer_for(&f);
    udas_security_snapshot_t snapshot;
    udas_resource_security_t policy={true,true,true,true};

    assert(udas_platform_security_snapshot(&source, 3U, &snapshot)==UDAS_SECURITY_OK);
    assert(snapshot.connection_generation==7U);
    assert(udas_platform_security_authorize(&snapshot,&policy,&authorizer,3U,2U)==UDAS_SECURITY_OK);
    assert(f.authorize_calls==1U);

    snapshot.link_encrypted=false;
    assert(udas_platform_security_authorize(&snapshot,&policy,&authorizer,3U,2U)==UDAS_SECURITY_ENCRYPTION_REQUIRED);
    assert(f.authorize_calls==1U);
    snapshot.link_encrypted=true; snapshot.link_authenticated=false;
    assert(udas_platform_security_authorize(&snapshot,&policy,&authorizer,3U,2U)==UDAS_SECURITY_AUTHENTICATION_REQUIRED);
    snapshot.link_authenticated=true; snapshot.bonded=false;
    assert(udas_platform_security_authorize(&snapshot,&policy,&authorizer,3U,2U)==UDAS_SECURITY_BONDING_REQUIRED);
    snapshot.bonded=true; snapshot.credential_valid=false;
    assert(udas_platform_security_authorize(&snapshot,&policy,&authorizer,3U,2U)==UDAS_SECURITY_CREDENTIAL_EXPIRED);
    snapshot.credential_valid=true; f.allow=false;
    assert(udas_platform_security_authorize(&snapshot,&policy,&authorizer,3U,2U)==UDAS_SECURITY_AUTHORIZATION_DENIED);
    f.allow=true; f.generation++;
    assert(udas_platform_security_authorize(&snapshot,&policy,&authorizer,3U,2U)==UDAS_SECURITY_AUTHORIZATION_DENIED);

    f.bump_generation_on_principal=true;
    assert(udas_platform_security_snapshot(&source,3U,&snapshot)==UDAS_SECURITY_AUTHORIZATION_DENIED);
    f.bump_generation_on_principal=false;
    f.fail_read=true;
    assert(udas_platform_security_snapshot(&source,3U,&snapshot)==UDAS_SECURITY_SOURCE_UNAVAILABLE);
    {
        udas_platform_security_source_t incomplete={0};
        snapshot.link_encrypted=true;
        snapshot.link_authenticated=true;
        snapshot.bonded=true;
        snapshot.principal_authenticated=true;
        snapshot.credential_valid=true;
        snapshot.connection_generation=99U;
        snapshot.principal_id="stale-principal";
        assert(udas_platform_security_snapshot(&incomplete,3U,&snapshot)==UDAS_SECURITY_SOURCE_UNAVAILABLE);
        assert(!snapshot.link_encrypted && !snapshot.link_authenticated && !snapshot.bonded);
        assert(!snapshot.principal_authenticated && !snapshot.credential_valid);
        assert(snapshot.connection_generation==0U && snapshot.principal_id==NULL);
    }
    puts("UDAS firmware platform security adapter tests passed");
    return 0;
}
