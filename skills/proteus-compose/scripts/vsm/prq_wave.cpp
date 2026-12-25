// Build as a Win32 DLL with the Proteus VSM SDK. No outputs or pin drivers.
#include <windows.h>
#include <cstdio>
#include <cstdlib>
#include <vsm.hpp>

static_assert(sizeof(void*) == 4 && DSIMTICK == 1e-12, "Requires 32-bit VSM with ps ticks");

class Recorder final : public IDSIMMODEL {
    IDSIMPIN* pins[4] = {};
    FILE* file = nullptr;
    ABSTIME end = 0;
    int count = 0;

    void close() {
        if (file) fclose(file);
        file = nullptr;
    }

public:
    ~Recorder() { close(); }
    INT isdigital(CHAR*) override { return TRUE; }
    VOID actuate(REALTIME, ACTIVESTATE) override {}
    BOOL indicate(REALTIME, ACTIVEDATA*) override { return FALSE; }
    VOID runctrl(RUNMODES mode) override {
        if (mode == RM_STOP) close();
    }

    VOID setup(IINSTANCE* inst, IDSIMCKT* circuit) override {
        wchar_t dir[MAX_PATH], path[MAX_PATH];
        DWORD len = GetEnvironmentVariableW(L"PRQ_WAVE_DIR", dir, MAX_PATH);
        if (!len || len >= MAX_PATH) return;
        char groupKey[] = "PRQGROUP", stopKey[] = "PRQSTOP";
        const char* group = inst->getstrval(groupKey);
        const char* stop = inst->getstrval(stopKey);
        if (!group || !stop) return;
        int index = atoi(group);
        end = _strtoi64(stop, nullptr, 10);
        if (index < 0 || index >= 64 || end <= 0 || end > 3600000000000000LL) return;
        if (swprintf_s(path, L"%s\\group-%02d.raw", dir, index) < 0) return;
        if (_wfopen_s(&file, path, L"wbx")) return;
        fprintf(file, "PRQ1 %d %lld\n", index, end);
        fflush(file);
        for (int i = 0; i < 4; ++i) {
            char name[] = {char('A' + i), 0};
            pins[i] = inst->getdsimpin(name, TRUE);
            if (!pins[i]) { close(); return; }
        }
        // Observe all delta cycles at the boundary before closing the capture.
        circuit->setcallback(end + 1, this, 1);
    }

    VOID simulate(ABSTIME time, DSIMMODES mode) override {
        if (!file || time > end) return;
        if (count == 1000000) {
            fprintf(file, "OVERFLOW\n");
            close();
            return;
        }
        fprintf(file, "%lld %d %d %d %d %d\n", time, int(mode), int(pins[0]->istate()),
                int(pins[1]->istate()), int(pins[2]->istate()), int(pins[3]->istate()));
        ++count;
    }

    VOID callback(ABSTIME time, EVENTID id) override {
        if (file && id == 1 && time == end + 1) {
            fprintf(file, "END %lld %d\n", time, count);
            close();
        }
    }
};

extern "C" __declspec(dllexport) IDSIMMODEL* createdsimmodel(CHAR*, ILICENCESERVER*) {
    return new Recorder();
}

extern "C" __declspec(dllexport) VOID deletedsimmodel(IDSIMMODEL* model) {
    delete static_cast<Recorder*>(model);
}

// The instrument symbol requests an active model even for a headless observer.
class Observer final : public IACTIVEMODEL {
public:
    VOID initialize(ICOMPONENT*) override {}
    ISPICEMODEL* getspicemodel(CHAR*) override { return nullptr; }
    IDSIMMODEL* getdsimmodel(CHAR*) override { return new Recorder(); }
    VOID plot(ACTIVESTATE) override {}
    VOID animate(INT, ACTIVEDATA*) override {}
    BOOL actuate(WORD, INT, INT, DWORD) override { return FALSE; }
};

extern "C" __declspec(dllexport) IACTIVEMODEL* createactivemodel(CHAR*, ILICENCESERVER*) {
    return new Observer();
}

extern "C" __declspec(dllexport) VOID deleteactivemodel(IACTIVEMODEL* model) {
    delete static_cast<Observer*>(model);
}
