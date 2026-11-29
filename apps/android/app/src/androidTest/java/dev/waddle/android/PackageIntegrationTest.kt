package dev.waddle.android

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.platform.app.InstrumentationRegistry
import dev.waddle.android.terminal.WaddleRuntime
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File
import java.util.concurrent.TimeUnit

class PackageIntegrationTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()
    private val runtime = WaddleRuntime(context)
    private fun shell(script: String, seconds: Long = 120, ok: Boolean = true): String {
        val log = File(context.cacheDir, "package-test-${System.nanoTime()}.log")
        val process = runtime.command(runtime.executable("bash"), "-c", script).redirectErrorStream(true).redirectOutput(log).start()
        try {
            assertTrue("Package command timed out: ${log.readText().takeLast(3000)}", process.waitFor(seconds, TimeUnit.SECONDS))
            val output = log.readText()
            if (ok) assertEquals(output.takeLast(5000), 0, process.exitValue()) else assertNotEquals(output, 0, process.exitValue())
            return output
        } finally { process.destroyForcibly(); log.delete() }
    }

    @Test fun downloadedElfScriptsAndSubprocessesWork() {
        assertTrue(shell("python -c \"import subprocess; assert subprocess.check_output(['/data/data/com.termux/files/usr/bin/sh', '-c', 'printf SHELL_OK']) == b'SHELL_OK'; print('SHELL_OK')\"").contains("SHELL_OK"))
        assertTrue(shell("pkg search numpy").contains("python-numpy"))
        assertTrue(shell("pkg install no-such-waddle-package", ok=false).contains("不存在"))
        assertTrue(shell("pkg reset", ok=false).contains("确认"))
        val folder = File(context.cacheDir, "exec-probe-${System.nanoTime()}").apply { mkdirs() }
        try {
            runtime.prepare()
            File(runtime.executable("bash")).copyTo(File(folder, "downloaded-bash"))
            File(folder, "downloaded-bash").setExecutable(true)
            File(folder, "script").apply { writeText("#!/usr/bin/env bash\nprintf 'SCRIPT_CHILD_OK'\n"); setExecutable(true) }
            assertTrue(shell("'${folder.path}/downloaded-bash' -c '\"${folder.path}/script\"'").contains("SCRIPT_CHILD_OK"))
            assertTrue(shell("""python - <<'PY'
import os, subprocess
path = '${folder.path}/downloaded-bash'
assert subprocess.check_output([path, '-c', 'printf PY_CHILD_OK']).decode() == 'PY_CHILD_OK'
import ctypes
lib = ctypes.CDLL(os.environ['LD_PRELOAD'])
argv = (ctypes.c_char_p * 4)(path.encode(), b'-c', b'exit 0', None)
env = (ctypes.c_char_p * (len(os.environ) + 1))(*[f'{k}={v}'.encode() for k,v in os.environ.items()], None)
pid = ctypes.c_int()
result = lib.posix_spawn(ctypes.byref(pid), path.encode(), None, None, argv, env)
assert result == 0, f'posix_spawn returned {result}'
assert os.waitpid(pid.value, 0)[1] == 0
print('SPAWN_OK')
PY""").contains("SPAWN_OK"))
        } finally { folder.deleteRecursively() }
    }

    @Test fun curatedPackagesAndTheirChildrenWork() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("waddlePackagesNetwork") == "true")
        // Explicit opt-in, disposable emulator only: exercises install, uninstall and reset.
        assumeTrue(android.os.Build.FINGERPRINT.contains("generic") || android.os.Build.MODEL.contains("SDK"))
        assertTrue(shell("pkg install nodejs ffmpeg ssh zip unzip numpy", 1200).contains("完成"))
        assertTrue(shell("node -e 'console.log(6 * 7)' && ssh -V && scp 2>&1 || test $? = 1").contains("42"))
        val folder = File(runtime.home, "package-acceptance-${System.nanoTime()}").apply { mkdirs() }
        try {
            assertTrue(shell("""cd '${folder.path}' && npm install is-number && node -e 'if (!require("is-number")("42")) process.exit(1); const cp=require("child_process"); cp.execFileSync(process.execPath,["-e","console.log(42)"],{stdio:"inherit"}); cp.execFileSync("sh",["-c","node -e \"console.log(7)\""],{stdio:"inherit"});' && npm exec -- node -e 'console.log("NPM_OK")'""", 300).contains("NPM_OK"))
            assertTrue(shell("""cd '${folder.path}' && python - <<'PY'
import numpy as np, subprocess, zipfile
from pathlib import Path
assert (np.array([1,2,3]) * 2).sum() == 12
subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=1','-y','sample.mp4'],check=True)
subprocess.run(['ffmpeg','-v','error','-i','sample.mp4','-y','sample.mp3'],check=True)
assert Path('sample.mp3').stat().st_size > 1000
with zipfile.ZipFile('中文.zip','w') as archive: archive.writestr('文件.txt','测试')
subprocess.run(['unzip','中文.zip'],check=True)
assert Path('文件.txt').read_text() == '测试'
subprocess.run(['zip','roundtrip.zip','文件.txt'],check=True)
print('PACKAGES_OK')
PY""").contains("PACKAGES_OK"))
            assertTrue(runtime.installedPackages().contains("nodejs"))
            assertTrue(shell("pkg uninstall nodejs && ! command -v node", 300).contains("完成"))
            shell("pkg install nodejs", 300)
            shell("pkg update", 300)
            // Leave installed packages for force-stop/upgrade acceptance. User data sentinel.
            File(runtime.home, "package-upgrade-marker.txt").writeText("preserve-user-file")
        } finally { folder.deleteRecursively() }
    }

    @Test fun packagesPersistAndResetPreservesBuiltinsAndUserData() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("waddlePackagesPersist") == "true")
        assumeTrue(android.os.Build.FINGERPRINT.contains("generic") || android.os.Build.MODEL.contains("SDK"))
        assertEquals("preserve-user-file", File(runtime.home, "package-upgrade-marker.txt").readText())
        assertTrue(shell("node -e 'console.log(42)' && python -c 'import numpy; print(numpy.arange(3).sum())' && ffmpeg -version").contains("42"))
        shell("'${runtime.environment().getValue("WADDLE_PACKAGE_PREFIX")}/bin/sh' -c 'python --version'")
        // A damaged metadata file must not prevent recovery.
        File(runtime.environment().getValue("WADDLE_PACKAGE_PREFIX"), ".waddle-packages.json").writeText("broken")
        shell("pkg reset --yes && ! command -v node && ! command -v ffmpeg")
        assertEquals("preserve-user-file", File(runtime.home, "package-upgrade-marker.txt").readText())
        assertTrue(shell("bash --version && git --version && curl --version && rg --version && python --version && pip --version").contains("Python 3.14"))
        if (BuildConfig.BUNDLED_AGENTS) assertTrue(shell("codex --version").contains("codex"))
        File(runtime.home, "package-upgrade-marker.txt").delete()
    }
}
