# Walkthrough

[walkthrough.mp4](walkthrough.mp4) shows the running application in about 4 minutes. It has captions
and no sound.

| Time | Part |
| --- | --- |
| 0:08 | Sign in |
| 0:12 | Overview |
| 0:16 | Upload |
| 0:25 | Processing in the background |
| 0:48 | Every file has a result |
| 0:56 | Overview |
| 1:04 | Review: PDF with text |
| 1:10 | Where a value comes from |
| 1:22 | Manual correction |
| 1:34 | Checked again at once |
| 1:40 | History |
| 1:48 | Scanned PDF, read with OCR |
| 1:58 | The text that OCR read |
| 2:05 | Picture (JPG) |
| 2:14 | Excel list |
| 2:22 | PDF compared with Excel |
| 2:30 | CSV |
| 2:39 | The same invoice twice |
| 2:45 | PDF compared with PDF |
| 2:56 | Failed file |
| 3:06 | Document list with filters |
| 3:14 | Search by meaning |
| 3:25 | Search for exact words |
| 3:34 | REST API |
| 3:42 | Measured results |

## How it was recorded

- On 2026-12-28 with commit `07ff172`: the real web application, API, worker, scheduler, database and
  OCR, in a test environment on Linux without Docker. Claude operated the pages with a script.
- The language model was not asked during the recording. Its answers are the ones that
  `gemini-3.5-flash-lite` gave for the same documents in the [evaluation](evaluation.md), played back
  after the same waiting time.
- The files are ten of the test documents in `backend/evaluation/dataset/files`. To repeat the
  walkthrough, upload them in your own installation.
