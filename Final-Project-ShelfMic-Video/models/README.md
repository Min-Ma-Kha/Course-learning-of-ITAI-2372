# Voice model files (not in git)

Put these two files here. They are about 120 MB together and are ignored by git.

| File | Download |
|---|---|
| kokoro-v1.0.int8.onnx | https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx |
| voices-v1.0.bin | https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin |

PowerShell, from the project folder:

```powershell
Invoke-WebRequest https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.int8.onnx -OutFile models\kokoro-v1.0.int8.onnx
Invoke-WebRequest https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin -OutFile models\voices-v1.0.bin
```

Kokoro's model weights are released under the Apache 2.0 license.
