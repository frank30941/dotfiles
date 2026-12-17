# nix-darwin Homebrew 第一期實作計畫

> 此計畫保留設計與驗收條件。實際操作依[工具指南](../../tool-management-guide.md)，啟用須另獲授權。

**Goal:** 以官方 nix-darwin 模組承接既有 Homebrew 清單，保留工具版本與 mise 分工。
**Architecture:** 在既有 nix flake 增加獨立 Darwin configuration。Home Manager 保持 standalone；清單保持單一來源，舊 Homebrew 入口保留相容性。
**Tech Stack:** Nix、nix-darwin、Python、zsh。
**Spec:** `docs/tool-management-design.md`。

## Global Constraints

- 保留既有 Node 版本、mise 宣告與專案 override。
- 保留原 nixpkgs／Home Manager lock 節點，僅新增 nix-darwin 26.05 input。
- 不安裝、升級或清除 Homebrew 套件；不信任 taps。
- 不載入私人 hooks、不讀秘密、不更動舊 repo。
- 先建置、比較及準備回復，再 activation。

## Review Focus

- 清單搬移後，`path:…/nix` 必須可獨立求值。
- Darwin 不得切換 HM 或接管 Determinate Nix。
- 官方生成的 Brewfile 不得增加套件或服務重啟選項。
- 新增 input 不得更新舊節點或 mise 版本。
- 首次 activation 的框架變更必須單獨審閱，不能假設僅改 Brew。

### Task 1: 設計與來源

**Files:** 設計文件、AGENTS.md、README.md、操作／移轉文件。

- 修訂設計，記錄分階段方案與驗收條件。
- 同步舊文件的過時說明，區分設定完成與系統啟用。

### Task 2: Darwin configuration

**Files:** `nix/flake.nix`、`nix/flake.lock`、`nix/hosts/darwin.nix`、`nix/modules/darwin/homebrew.nix`、`nix/homebrew-manifest.nix`、`homebrew/manifest.nix`、`bin/dotfiles`、`tests/darwin.py`。
**Interfaces:** 產生 `darwinConfigurations.local`；保留原 HM 與套件輸出。

- 先加入求值測試並確認缺少 Darwin 輸出時失敗。
- 新增官方 input、最小設定與單一清單來源，更新白名單。
- 求值測試確認清單、無升級／清理、Nix 管理停用及 shell integration 停用。
- 比較既有 lock 節點與 mise 檔案；執行現有測試。

### Task 3: 產物與交付

**Files:** 操作指南與 runbook。

- dry-run 後建置，審閱產物及官方 Brewfile；執行唯讀 Homebrew check。
- 審閱首次 activation 影響並記錄回復限制。
- 請獨立 reviewer 檢查整體變更，修正具體問題。
- 交付已驗證來源與實際狀態；未完成系統範圍確認時不 activation。
