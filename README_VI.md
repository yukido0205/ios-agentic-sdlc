# iOS Agentic SDLC (`ios-agentic-sdlc`)

> 🌐 **Ngôn ngữ:** [English (README.md)](./README.md) | **Tiếng Việt**
>
> 📖 **Tài liệu tra cứu:** [Command Reference & Cài đặt thủ công](./docs/COMMANDS.md) · 🤖 **Bộ công cụ song sinh cho Android:** [`android-agentic-sdlc`](https://github.com/yukido0205/android-agentic-sdlc)

Bộ quy tắc (rules), pre-tool hooks, sub-agent độc lập và workflow lắp ghép dành cho lập trình viên iOS dùng **Claude Code**, **Gemini CLI**, hoặc **Antigravity**.

Các trợ lý AI viết từng View Swift độc lập rất nhanh, nhưng khi thả vào codebase Xcode thực tế, chúng thường tự đoán spec còn thiếu, xả ra PR 2.000 dòng, làm hỏng `DerivedData` dùng chung hoặc `project.pbxproj`, tạo ra lỗi race condition ngầm với Swift Concurrency / Combine `@Published`, và sửa lan sang file không liên quan khi fix bug.

Thay vì viết system prompt ngày càng dài để rồi model dần quên, bộ công cụ này bổ sung các lớp bảo vệ nhẹ và kiểm chứng được để bạn ship PR nhỏ, sạch ($\le 300$ dòng) và kiểm thử thực tế trên iOS Simulator trước khi mở Pull / Merge Request.

*(Toàn bộ skill và sub-agent đều dùng tiền tố `ios-*` để lập trình viên làm cả iOS lẫn Android có thể cài song song `ios-agentic-sdlc` và [`android-agentic-sdlc`](https://github.com/yukido0205/android-agentic-sdlc) trên cùng một máy Mac mà không bao giờ đụng tên.)*

---

## Công cụ này giúp gì cho việc dev iOS hằng ngày?

### 1. Biến PRD mơ hồ thành các PR nhỏ, dễ review ($\le 300$ dòng)
Yêu cầu AI code cả tính năng trong một phiên chat dễ dẫn đến bịa API và tạo diff khổng lồ.
* **`/ios-plan-feature`** đối chiếu PRD và Figma thành một file `PLAN.md` duy nhất kèm edge cases (Anomaly Triangle) và câu hỏi Slack sẵn sàng gửi đi trước khi viết dòng Swift nào.
* **`/ios-plan-slicing`** đóng băng model Swift, protocol service và state ViewModel dùng chung trong `CONTRACT.md`, rồi chia nhỏ thành các vertical step ($\le 300$ dòng/PR). Chạy `/clear` giữa `init` $\to$ `plan` $\to$ `step` giúp context luôn sạch và tránh model bị trôi ngữ cảnh.
* **`/ios-design-state`** mô hình hóa luồng ViewModel/Actor phức tạp thành Mermaid `stateDiagram-v2` + Transition & Guard Table (`IGNORE` chống double-tap, `DROP` bỏ stale callback) và kiểm chuẩn tĩnh với `validate-statechart.py` (0 token) để dev review logic trước khi agent viết code.

### 2. Bảo vệ chuẩn Xcode/Swift & Chặn lỗi hồi quy (Regression)
* **`hooks/ios-guard.py` (`<20ms`, 0 token)** chạy trực tiếp trên cả Antigravity và Claude Code trước khi ghi file hoặc chạy lệnh để chặn `xcodebuild` thiếu `-derivedDataPath`, chặn `xcrun simctl ... booted` khi có từ 2 Simulator đang bật, chặn `git push` thẳng lên nhánh bảo vệ (`main`/`master`/`develop`/`release/*`), chặn tap tọa độ (`point:`) trong Maestro YAML và chặn gọi `maestro test` trần làm ngập context.
* **`/ios-test-hunter` + `/ios-guard-blast`** tách biệt hoàn toàn bước chẩn đoán và bước sửa code: agent phải chứng minh root cause ở chế độ chỉ đọc (soi lỗi hủy `Task` Swift Concurrency, bẫy `@Published` phát ở `willSet` của Combine, retain cycle, lỗi decode `Codable`) và khóa **Allowlist** các file được sửa trước khi chạm vào production code.

### 3. Kiểm thử trên iOS Simulator mà không tràn token
Sau khi code xong, `/ios-test-author` chứng minh trực tiếp từng AC trên iOS Simulator qua **Maestro MCP** (`inspect_screen` + gom nhóm `run`), tự ghi nhận popup/overlay vào `.maestro/_shared/popups.json` và đóng băng thành file YAML chuẩn hóa qua `validate-flow.py`. Ở các lần chạy lại, `suite-runner.py` tự chiếm khóa (lease) một Simulator UDID đang rảnh, tự tắt các cảnh báo hệ thống iOS (ATT, Location, Notification, Save Password) và chạy trên cửa sổ Terminal riêng để log không làm ngập context LLM. Khi cần đối chiếu giao diện Figma chính xác từng điểm (`pt`) và mã màu hex, `device.py check` kiểm tra tự động mà không tốn token đọc ảnh toàn màn hình.

---

## Cơ chế hoạt động: 3 lớp gọn nhẹ

Thay vì nhồi mọi hướng dẫn vào một prompt khổng lồ, các quy tắc được tách theo mức độ bắt buộc:

![Cách đội ngũ iOS AI Agent vận hành](./docs/assets/how-it-works.svg)

1. **Always-On Swift Hygiene (`rules/ios-hygiene.md`):** Tự động nạp cho mọi tác vụ code với 0 chi phí gọi tool. Ép dùng Lean SOLID, `guard` early-return, cấm force unwrap (`!`/`as!`) trên dữ liệu runtime, dọn `print()` thừa và tôn trọng quy ước riêng trong `CLAUDE.md` / `AGENTS.md` của dự án.
2. **Pre-Tool Mechanical Gate (`hooks/ios-guard.py`):** LLM có thể quên hướng dẫn khi context phình to, còn script Python thì không. Chạy trong `<20ms` trước mọi thao tác sửa file hoặc chạy shell trên cả Antigravity (`hooks.json`) và Claude Code (`hookSpecificOutput`).
3. **Human-in-the-Loop Decision Gates:** Workflow dừng lại đúng **3 chốt duyệt giá trị cao** (*Duyệt Kế hoạch & Statechart* $\to$ *Duyệt Review & Bằng chứng Simulator* $\to$ *Ship PR/MR*) để bạn tập trung duyệt kiến trúc và hành vi thay vì soi từng dòng boilerplate.

---

## Các luồng làm việc hằng ngày

### Xây dựng tính năng mới (`PRD` $\to$ `PR`)

```bash
# 1. Chuẩn hóa PRD/Figma thành một file kế hoạch gọn nhẹ
/ios-plan-feature docs/prds/checkout-discount.md

# 2. Đóng băng contract Swift & statechart dùng chung, sau đó /clear trước khi cắt slice
/ios-plan-slicing init EPIC-42
# /clear
/ios-plan-slicing plan slice-01
# /clear

# 3. Triển khai từng vertical step (<= 300 dòng) kèm review 2-Pass & Simulator QA
/ios-plan-slicing step slice-01 step-01

# 4. Prove AC trực tiếp qua Maestro MCP & đóng băng flow YAML đã validate
/ios-test-author plans/EPIC-42/PLAN.md --domain 04-discount

# 5. Chạy lại flow đã đóng băng ở session mới để regression (0 tràn token) & ship MR
python3 .agents/skills/ios-test-runner/scripts/suite-runner.py .maestro/EPIC-42/04-discount/ -m step --install
/ios-ship-mr
```

### Fix bug có bằng chứng trên Simulator (`/ios-flow-bug`)

```bash
/ios-flow-bug APP-8092
```

1. **Chẩn đoán & Khóa phạm vi:** `ios-test-hunter` (read-only) tìm root cause; `ios-guard-blast` khóa allowlist các file được sửa; `ios-design-state --delta` vẽ `Before -> After` nếu lỗi dính tới state/timing $\to$ **Gate 1 (Bạn duyệt)**.
2. **Sửa lỗi & Unit Test theo từng Layer:** Áp dụng bản vá tối giản theo `ios-hygiene.md`, kiểm soát sạch `project.pbxproj` và viết unit test (Swift Testing / XCTest) cho từng layer có logic.
3. **Review 2-Pass & Kiểm chứng Simulator song song:** Chạy song song `ios-code-reviewer` và `ios-qc-tester` (`suite-runner.py --install` + negative control) $\to$ **Gate 2 (Bạn duyệt)** $\to$ `/ios-ship-mr` (**Gate 3**).

---

## Chạy song song nhiều Agent iOS an toàn trên 1 máy Mac

Chạy đồng thời hai agent iOS trên cùng một máy Mac thường gây 3 xung đột: nhiều tiến trình `xcodebuild` làm hỏng `DerivedData` chung và ngốn sạch RAM, lệnh `xcrun simctl ... booted` đè lên Simulator của phiên khác, và `git worktree` thiếu các file `.xcconfig` / `GoogleService-Info.plist` bị gitignore.

Ba script gọn nhẹ giúp cô lập hoàn toàn các phiên chạy song song:

* **`.agents/scripts/init-worktree.sh <TICKET>` (`<0.2s`):** Tạo `.worktrees/<TICKET>` và tự động symlink các file bị gitignore như `Secrets.xcconfig`, `Local.xcconfig`, `GoogleService-Info.plist`, `.env`, `.agents/`, và `.claude/`.
* **`.agents/scripts/xcode-build.py`:** Dùng semaphore mức OS (`fcntl.flock()` tại `/tmp/ios_xcode_locks/slot-*.lock`), tách `-derivedDataPath /tmp/ios-sdlc-derived-data` và giới hạn `-jobs 4` trong worktree để xếp hàng build mượt mà, không tràn RAM.
* **`suite-runner.py --install`:** Chiếm khóa mutex trên một iOS Simulator UDID đang rảnh (`/tmp/ios_sim_locks/<udid>.lock`), cài `.app` chỉ riêng lên UDID đó và chạy Maestro test độc lập.

```bash
# Chạy song song nhiều bug và task iOS từ một prompt duy nhất
/ios-flow-queue PAY-101 (bug: crash khi pop màn hình), APP-105 (task: thêm bộ lọc ngày)
```

### Jira & MR Watchers 2 chế độ (`work-hours` & `after-hours`)

Mở sẵn 1 Coordinator session buổi sáng (`/ios-watch-jira start`) hoặc chạy `.agents/scripts/watch-daemon.py` ở background với **0 token khi chờ**:

* **`work-hours` (08:30–18:00 Thứ 2–Thứ 6):** Python tự poll Jira & GitLab/GitHub MR/PR ở 0 token, chạy `git blame` trên stacktrace Swift/ObjC + phân loại sơ bộ comment `BLOCK` / `WARNING` / `INFO`, và chỉ đánh thức Coordinator session khi có việc mới (giữ nguyên các Gate duyệt trực tiếp).
* **`after-hours` (Sau giờ làm & Cuối tuần):** Tự động chuyển sang pool chạy song song các fresh worker độc lập trong `.worktrees/<TICKET>` — chọn phương án khớp yêu cầu nhất (hoặc soạn Re-assign Draft nếu blame chỉ rõ lỗi từ commit của author khác), kiểm chứng đầy đủ (`xcode-build.py` + Swift Testing/XCTest + `ios-code-reviewer` + `ios-qc-tester` `--headless`), tạo **Draft MR/PR**, và ghi **Morning Digest 2 tầng** (`plans/_overnight/YYYY-MM-DD/INDEX.md` + file chi tiết từng ticket/MR) để sáng hôm sau duyệt trong 5 phút.

---

## Bắt đầu nhanh (Quick Start)

### Yêu cầu môi trường
* macOS đã cài Xcode (`xcodebuild` & `xcrun simctl`) và Python 3.9+
* Đã cài [Maestro CLI](https://maestro.mobile.dev/) (`curl -fsSL "https://get.maestro.mobile.dev" | bash`)
* Ít nhất một iOS Simulator đang bật (`xcrun simctl list devices booted`)

### Cài đặt

Clone repository này một lần, sau đó liên kết hoặc copy cấu hình vào dự án iOS của bạn (hoặc cài global):

```bash
git clone https://github.com/yukido0205/ios-agentic-sdlc.git
cd ios-agentic-sdlc
chmod +x install.sh

# Cài vào một dự án iOS cụ thể (hỗ trợ cả Antigravity/Gemini CLI & Claude Code)
./install.sh --project /path/to/your-ios-app --target all

# Hoặc cài global cho mọi dự án trên máy (sống chung an toàn với android-agentic-sdlc)
./install.sh --global --target all
```

*(Dùng `--target agy` nếu chỉ cài cho Antigravity/Gemini CLI, `--target claude` cho Claude Code, `--copy` để commit trực tiếp vào repo, `--with-root-scripts` nếu muốn đặt thêm helper scripts ở `<project>/scripts/`, hoặc `--stealth` nếu muốn lưu toàn bộ `plans/` & `.maestro/` ra ngoài repo tại `<kit>/work/<repo>/`. Xem [`docs/COMMANDS.md`](./docs/COMMANDS.md#3-manual-installation--directory-layout) nếu muốn cài thủ công.)*

### Tùy chọn: Lớp bọc Maestro MCP lọc node rác (Layout-Only Filter)

Để tự động loại bỏ các container thuần layout khỏi kết quả `inspect_screen` trước khi đi vào context LLM — chỉ giữ lại node có `id`, `text`, `accessibilityText`, `value` hoặc `clickable="true"` — trỏ cấu hình MCP server `maestro` sang `scripts/maestro-mcp-wrapper.py`:

```json
{
  "mcpServers": {
    "maestro": {
      "command": "python3",
      "args": ["/path/to/ios-agentic-sdlc/scripts/maestro-mcp-wrapper.py"]
    }
  }
}
```

*(Đặt `MAESTRO_WRAPPER_RAW=1` để tắt lọc tạm thời, `MAESTRO_WRAPPER_MAX_NODES=120` để chỉnh giới hạn node, `MAESTRO_WRAPPER_MAX_INSPECTS=20` để chỉnh ngưỡng ngắt mạch session (`0` = không giới hạn), hoặc lọc file trực tiếp bằng `python3 scripts/maestro-mcp-wrapper.py --filter dump.xml`.)*

---

## Tổng quan 13 Skills

Cú pháp đầy đủ, tham số và cờ lệnh được tài liệu hóa chi tiết tại [`docs/COMMANDS.md`](./docs/COMMANDS.md).

| Giai đoạn | Skill | Vai trò |
| :--- | :--- | :--- |
| **Plan** | `/ios-plan-feature` | Gom PRD/Figma rời rạc thành một file `PLAN.md` gọn nhẹ + câu hỏi làm rõ trên Slack. |
| **Plan** | `/ios-plan-slicing` | Chia epic thành Swift `CONTRACT.md` + các vertical step ($\le 300$ dòng) qua từng session sạch. |
| **Design** | `/ios-design-state` | Thiết kế & kiểm chuẩn tĩnh Statechart (`stateDiagram-v2` + Transition Table qua `validate-statechart.py`). |
| **Diagnose** | `/ios-test-hunter` | Điều tra root cause iOS ở chế độ chỉ đọc (Concurrency, Combine, Lifecycle, Decoding, Leaks). |
| **Guard** | `/ios-guard-blast` | Khóa allowlist các file được phép sửa và sinh ma trận regression 3 tầng cho iOS. |
| **Verify** | `/ios-test-author` | Prove AC trực tiếp trên Simulator qua Maestro MCP và đóng băng YAML (`validate-flow.py`). |
| **Verify** | `/ios-test-runner` | Chạy bộ Maestro trên Terminal ngoài với khóa Simulator UDID & kiểm tra Figma theo `pt`. |
| **Flow** | `/ios-flow-bug` | Quy trình fix bug khép kín (*Diagnose* $\to$ *Fix* $\to$ *Prove* $\to$ *Ship*) với 3 chốt duyệt. |
| **Flow** | `/ios-flow-task` | Quy trình triển khai task độc lập trong sprint không cần file contract từ đầu. |
| **Flow** | `/ios-flow-queue` | Chạy song song nhiều ticket iOS trong các git worktree cô lập với duyệt Gate theo lô. |
| **Watch** | `/ios-watch-jira` | Theo dõi Jira được assign: chẩn đoán Swift root cause + `git blame` để re-assign hoặc tự fix (`work-hours` & `after-hours`). |
| **Watch** | `/ios-watch-mr` | Tự tạo Draft MR/PR và phân loại feedback `BLOCK` / `WARNING` / `INFO` kèm đối chiếu code thật (Claim Check). |
| **Ship** | `/ios-ship-mr` | Kiểm toán Swift/`pbxproj` diff đối chiếu log test và soạn conventional commit + mô tả PR/MR. |

### Sub-Agent độc lập (`agents/`)

Được `install.sh` tự động cài vào `.agents/agents/` (Antigravity) và `.claude/agents/` (Claude Code, tự động map tên tool tương ứng):

| Agent | Quyền hạn | Vai trò |
| :--- | :--- | :--- |
| **`ios-code-reviewer`** | Chỉ đọc (`git diff` / `read_file`) | Review **tổng thể trước, chi tiết sau (2-Pass Holistic-First)** từ ngữ cảnh sạch: dựng bản đồ luồng, đối chiếu Statechart 1-1 và **Layer-by-Layer Unit Test Coverage Gate** rồi soi sâu **Swift Concurrency/Combine races, State Leakage, Silent Failures**, `project.pbxproj`, blast radius và hygiene (`APPROVE` / `REQUEST_CHANGES`; mốc ~300 dòng chỉ tham khảo). |
| **`ios-qc-tester`** | Chỉ ghi test (`qc-checklist.md` + `.maestro/**`) | Thiết kế QC Test Plan độc lập phân loại 4 **Execution Modes** (`E2E-Real`, `E2E-Fault`, `E2E-Stress`, `Unit-Test-Delegated`), chạy **Playbook Concurrency & Fault-Injection 3 tầng** cho iOS Simulator qua Maestro + `suite-runner.py --install`, trả verdict `PASS` / `PASS_WITH_GAPS` / `FAIL` / `BLOCKED` để không bao giờ âm thầm bỏ qua lỗi mạng/race condition. |

Hai agent này có thể gọi trực tiếp hoặc chạy song song tự động ở Phase 3 của `/ios-flow-task`, `/ios-flow-bug` và Phase C của `/ios-plan-slicing step`.

---

## Giấy phép (License)

Phát hành theo giấy phép [MIT License](./LICENSE).

*iOS, Swift, Xcode, Apple, Claude, Gemini, Antigravity, Maestro, Figma, Jira, GitLab, GitHub và Slack là thương hiệu thuộc sở hữu của các đơn vị tương ứng. Đây là bộ công cụ mã nguồn mở độc lập, không trực thuộc, không được tài trợ hay chứng nhận chính thức bởi bất kỳ đơn vị nào nêu trên.*
