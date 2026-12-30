// Test bench. Only the TXD and RTS outputs of a virtual terminal are driven.
#include <windows.h>
#include <cstdio>
#include <cstdlib>
#include <vsm.hpp>

static_assert(sizeof(void*) == 4 && DSIMTICK == 1e-12, "Win32, ps ticks required");

class Driver final : public IDSIMMODEL {
    IDSIMPIN* pins[2] = {};
    IDSIMCKT* ckt = nullptr;
    FILE* stream = nullptr;
    int group = -1, channel = 0, level = 0;

    void close() {
        if (stream) fclose(stream);
        stream = nullptr;
    }
    void next(ABSTIME now) {
        ABSTIME t;
        while (stream && fscanf_s(stream, "%lld%d%d", &t, &channel, &level) == 3) {
            if (channel / 2 != group) continue;
            if (t < now || channel < 0 || level < 0 || level > 2) break;
            ckt->setcallback(t, this, 1);
            return;
        }
        close();
    }
public:
    ~Driver() { close(); }
    INT isdigital(CHAR*) override { return TRUE; }
    VOID actuate(REALTIME, ACTIVESTATE) override {}
    BOOL indicate(REALTIME, ACTIVEDATA*) override { return FALSE; }
    VOID runctrl(RUNMODES mode) override { if (mode == RM_STOP) close(); }
    VOID simulate(ABSTIME, DSIMMODES) override {}
    VOID setup(IINSTANCE* inst, IDSIMCKT* circuit) override {
        wchar_t path[MAX_PATH];
        DWORD len = GetEnvironmentVariableW(L"PRQ_JOINT_INPUT", path, MAX_PATH);
        if (!len || len >= MAX_PATH) return;
        char key[] = "PRQGROUP", tx[] = "TXD", rts[] = "RTS";
        const char* value = inst->getstrval(key);
        if (!value) return;
        group = atoi(value);
        if (group < 0 || group > 2 || _wfopen_s(&stream, path, L"rb")) return;
        pins[0] = inst->getdsimpin(tx, TRUE);
        pins[1] = inst->getdsimpin(rts, TRUE);
        ckt = circuit;
        next(0);
    }
    VOID callback(ABSTIME time, EVENTID) override {
        if (pins[channel % 2]) pins[channel % 2]->setstate(time, 0, level == 2 ? FLT : level ? SHI : SLO);
        next(time);
    }
};

extern "C" __declspec(dllexport) IDSIMMODEL* createdsimmodel(CHAR*, ILICENCESERVER*) { return new Driver(); }
extern "C" __declspec(dllexport) VOID deletedsimmodel(IDSIMMODEL* m) { delete static_cast<Driver*>(m); }
class Fixture final : public IACTIVEMODEL {
public:
    VOID initialize(ICOMPONENT*) override {}
    ISPICEMODEL* getspicemodel(CHAR*) override { return nullptr; }
    IDSIMMODEL* getdsimmodel(CHAR*) override { return new Driver(); }
    VOID plot(ACTIVESTATE) override {}
    VOID animate(INT, ACTIVEDATA*) override {}
    BOOL actuate(WORD, INT, INT, DWORD) override { return FALSE; }
};
extern "C" __declspec(dllexport) IACTIVEMODEL* createactivemodel(CHAR*, ILICENCESERVER*) { return new Fixture(); }
extern "C" __declspec(dllexport) VOID deleteactivemodel(IACTIVEMODEL* m) { delete static_cast<Fixture*>(m); }
