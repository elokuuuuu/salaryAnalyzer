# Claude Code Hooks Configuration Guide

## Overview

Hooks allow you to run commands automatically in response to Claude Code events. However, **poorly configured hooks can cause infinite retry loops** and block your workflow.

## Hook Failure Problem

**Symptom**: Hook fails repeatedly (>10 times) without stopping
**Impact**:
- Wastes resources
- Slows down workflow
- Can cause infinite loops
- Blocks Claude from proceeding

**Root Cause**: Missing retry limits and failure handling

## Best Practices

### 1. Correct Hook Structure

Hooks go in `.claude/settings.json`:

```json
{
  "hooks": {
    "PostToolUse": [
      {
        "matcher": "Write|Edit",
        "hooks": [
          {
            "type": "command",
            "command": "jq -r '.tool_input.file_path // empty' | { read file_path; if [ -n \"$file_path\" ] && echo \"$file_path\" | grep -q 'plans/.*\\.md$'; then bash .claude/scripts/safe-graph-update.sh \"$file_path\" 2>/dev/null || true; fi; }"
          }
        ]
      }
    ]
  }
}
```

**Key Points:**
- Hooks are in `settings.json` (checked into git for team)
- Command uses bash subshell with `read` to capture file path
- Includes `|| true` for graceful failure (non-blocking)
- Filters to only run on `plans/**/*.md` files
- Redirects stderr with `2>/dev/null` to avoid noise

### 2. Make Commands Fail Gracefully

Always append `|| true` to prevent hook failures from blocking:

```bash
# Good - fails gracefully
python3 .claude/scripts/graph.py --check-path $PATH || true

# Bad - failure blocks Claude
python3 .claude/scripts/graph.py --check-path $PATH
```

### 3. Add Timeout Guards

Protect against hanging commands:

```json
{
  "command": "timeout 10s python3 .claude/scripts/graph.py --check-path $PATH || true",
  "timeout": 15000
}
```

Double protection:
- `timeout 10s` - Linux/macOS command-level timeout
- `"timeout": 15000` - Claude Code timeout (slightly longer as buffer)

### 4. Use Specific Path Matchers

Match only the files that need processing to avoid unnecessary hook runs:

| Pattern | Matches | Use Case |
|---------|---------|----------|
| `plans/**/*` | All files in plans/ | ❌ Too broad - includes images, xlsx, etc. |
| `plans/**/*.md` | Only .md files in plans/ | ✅ Good - documentation only |
| `plans/brd/**/*.md` | Only .md in plans/brd/ | ✅ More specific |
| `*.md` | All .md files | ❌ Too broad - includes root README.md |
| `**/*.md` | All .md files anywhere | ❌ Too broad - performance issue |

**Why specificity matters:**
```
Bad: path: "plans/**/*"
→ Triggers on: .md, .xlsx, .png, .json (wastes resources)
→ Hook runs 100 times when only 20 needed

Good: path: "plans/**/*.md"
→ Triggers on: .md only
→ Hook runs 20 times, saves 80% of executions
```

**Example - Multiple patterns:**
```json
{
  "postToolUse": [
    {
      "matcher": {
        "toolName": "Write|Edit",
        "path": "plans/**/*.md"
      },
      "command": "bash .claude/scripts/safe-graph-update.sh $PATH"
    },
    {
      "matcher": {
        "toolName": "Write",
        "path": "src/**/*.ts"
      },
      "command": "npm run lint-staged"
    }
  ]
}
```

### 5. Keep Hooks Fast

| Duration | Recommendation |
|----------|----------------|
| < 1s | Excellent |
| 1-2s | Good |
| 2-5s | Acceptable |
| > 5s | Too slow - optimize or make async |

**Slow hooks block your workflow.** If a hook needs > 5s, consider:
- Running it on-demand instead of as a hook
- Making it asynchronous
- Optimizing the script

### 5. Add Dependency Checks

Check if required tools exist before running:

```json
{
  "command": "command -v python3 >/dev/null 2>&1 && python3 .claude/scripts/graph.py --check-path $PATH || true"
}
```

Or use a wrapper script:

```bash
#!/bin/bash
# .claude/scripts/safe-graph-update.sh

if ! command -v python3 &> /dev/null; then
  echo "Python3 not found, skipping graph update"
  exit 0
fi

if [ ! -f ".claude/scripts/graph.py" ]; then
  echo "graph.py not found, skipping"
  exit 0
fi

# Full regeneration (scans all files in plans/)
timeout 180s python3 .claude/scripts/graph.py || true
```

Then in settings.json:
```json
{
  "command": "bash .claude/scripts/safe-graph-update.sh $PATH",
  "timeout": 180000
}
```

## Failure Action Strategy

Choose the right `failureAction` based on hook criticality:

| Hook Type | Criticality | Recommended Action |
|-----------|-------------|-------------------|
| Documentation updates (graph.py) | Low | `"warn"` - Show warning, continue |
| Linting/formatting | Medium | `"warn"` - Show warning, continue |
| Security checks | High | `"error"` - Stop and ask user |
| Required validations | Critical | `"error"` - Stop and ask user |

**Example - Non-critical hook:**
```json
{
  "command": "timeout 180 python3 .claude/scripts/graph.py || true",
  "timeout": 180000,
  "retries": {
    "maxAttempts": 3,
    "failureAction": "warn"
  }
}
```

**Example - Critical hook:**
```json
{
  "command": "npm run validate-security",
  "retries": {
    "maxAttempts": 2,
    "failureAction": "error"
  }
}
```

## Debugging Hook Failures

If a hook keeps failing:

### 1. Check Hook Logs

Claude Code logs hook output. Look for:
```
[Hook Failed] postToolUse: python3 .claude/scripts/graph.py
Exit code: 1
Stderr: ModuleNotFoundError: No module named 'networkx'
```

### 2. Test Command Manually

Run the hook command directly:
```bash
cd /path/to/project
python3 .claude/scripts/graph.py --check-path plans/brd/README.md
```

### 3. Common Issues

| Error | Cause | Fix |
|-------|-------|-----|
| `ModuleNotFoundError` | Missing Python package | Install: `pip3 install --user <package>` |
| `command not found` | Tool not installed | Install tool or remove hook |
| `Permission denied` | Script not executable | `chmod +x scripts/*.sh` |
| `Timeout` | Script too slow | Optimize script or increase timeout |
| `File not found` | Path mismatch | Check $PATH variable substitution |

### 4. Temporary Disable

To temporarily disable a problematic hook:

```json
{
  "postToolUse": [
    {
      "matcher": {
        "toolName": "Write|Edit",
        "path": "plans/**/*"
      },
      "command": "python3 .claude/scripts/graph.py --check-path $PATH || true",
      "enabled": false
    }
  ]
}
```

Or delete `.claude/settings.json` entirely (hooks are optional).

## Example: Robust Hook Configuration

```json
{
  "postToolUse": [
    {
      "matcher": {
        "toolName": "Write|Edit",
        "path": "plans/**/*"
      },
      "command": "bash .claude/scripts/safe-graph-update.sh $PATH",
      "retries": {
        "maxAttempts": 3,
        "backoff": "exponential",
        "failureAction": "warn"
      },
      "timeout": 10000,
      "enabled": true
    }
  ],
  "preToolUse": [],
  "onError": []
}
```

With `.claude/scripts/safe-graph-update.sh`:
```bash
#!/bin/bash
set -e

# Exit early if tools missing
command -v python3 >/dev/null 2>&1 || exit 0

# Exit early if script missing
[ -f ".claude/scripts/graph.py" ] || exit 0

# Run with timeout and graceful failure
timeout 10s python3 .claude/scripts/graph.py --check-path "$1" || {
  echo "Graph update failed (non-critical), continuing..."
  exit 0
}
```

## Migration Guide

### Old Configuration (Problematic)

```json
{
  "postToolUse": [{
    "matcher": { "toolName": "Write|Edit", "path": "plans/**/*" },
    "command": "python3 .claude/scripts/graph.py --check-path $PATH"
  }]
}
```

**Problems:**
- ❌ No retry limit (infinite retries)
- ❌ No timeout (can hang forever)
- ❌ Failures block Claude
- ❌ Too broad path matcher (triggers on images, xlsx, etc.)

### New Configuration (Robust)

```json
{
  "postToolUse": [{
    "matcher": { "toolName": "Write|Edit", "path": "plans/**/*.md" },
    "command": "bash .claude/scripts/safe-graph-update.sh $PATH",
    "retries": {
      "maxAttempts": 3,
      "backoff": "exponential",
      "failureAction": "warn"
    },
    "timeout": 5000
  }]
}
```

**Improvements:**
- ✅ Max 3 retry attempts (stops infinite loops)
- ✅ 5 second timeout per attempt (prevents hanging)
- ✅ Exponential backoff between retries (less aggressive)
- ✅ Warns but doesn't block on failure (non-blocking)
- ✅ Specific path matcher `**/*.md` (only markdown files)
- ✅ Safe wrapper script with multiple protections

## When to Ask User for Help

Configure `"failureAction": "error"` when:
1. Hook has failed `maxAttempts` times
2. Issue is not automatically fixable
3. User intervention is needed
4. Hook is critical to workflow

Claude Code will then:
1. Stop execution
2. Show error message with hook details
3. Ask: "Hook 'postToolUse:graph.py' failed 3 times. What would you like to do?"
   - Fix and retry
   - Skip this hook
   - Disable hook permanently
   - Continue without hook

## Summary Checklist

When configuring hooks, ensure:

- [ ] `maxAttempts` set (2-3 recommended)
- [ ] `timeout` set (5000-10000ms recommended)
- [ ] `failureAction` appropriate for criticality
- [ ] Command ends with `|| true` for graceful failure
- [ ] Hook completes in < 2 seconds ideally
- [ ] Dependencies checked before execution
- [ ] Tested manually before committing

**Remember**: Hooks are helpers, not requirements. It's better to have no hook than a broken one that blocks your workflow.
