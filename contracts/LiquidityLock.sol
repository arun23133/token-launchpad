// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

interface ILockToken {
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
    function transfer(address to, uint256 amount) external returns (bool);
    function balanceOf(address account) external view returns (uint256);
}

/// @title LiquidityLock
/// @notice Time-lock LP (or any ERC-20) tokens: deposit now, withdraw only
///         after the unlock time. Locks can be extended, never shortened.
/// @dev UNAUDITED - testnet / educational use only. A lock is only as
///      trustworthy as the token contract behind the LP pair; verify the
///      locked token really is the LP token for the advertised pool.
contract LiquidityLock {
    struct Lock {
        address token; address owner; uint256 amount; uint64 unlockTime; bool withdrawn;
    }
    Lock[] public locks;
    bool public paused;
    address public admin;
    uint256 private _lock = 1;

    event Locked(uint256 indexed lockId, address indexed token, address indexed owner,
        uint256 amount, uint64 unlockTime);
    event Extended(uint256 indexed lockId, uint64 newUnlockTime);
    event Withdrawn(uint256 indexed lockId, uint256 amount);
    event Paused(bool paused);

    error NotAdmin(); error ContractPaused(); error ZeroAddress(); error ZeroAmount();
    error UnlockInPast(); error NotLockOwner(); error StillLocked(uint64 unlockTime);
    error AlreadyWithdrawn(); error CannotShorten(); error TransferFailed(); error Reentrant(); error LockNotFound();

    modifier nonReentrant() {
        if (_lock != 1) revert Reentrant(); _lock = 2; _; _lock = 1;
    }
    constructor() { admin = msg.sender; }
    function setPaused(bool paused_) external {
        if (msg.sender != admin) revert NotAdmin();
        paused = paused_; emit Paused(paused_);
    }
    /// @notice Lock tokens you own (approve this contract first).
    function lock(address token, uint256 amount, uint64 unlockTime)
        external nonReentrant returns (uint256 lockId)
    {
        if (paused) revert ContractPaused();
        if (token == address(0)) revert ZeroAddress();
        if (amount == 0) revert ZeroAmount();
        if (unlockTime <= block.timestamp) revert UnlockInPast();
        uint256 balBefore = ILockToken(token).balanceOf(address(this));
        if (!ILockToken(token).transferFrom(msg.sender, address(this), amount)) revert TransferFailed();
        // Fee-on-transfer tokens would make the lock undercollateralised.
        if (ILockToken(token).balanceOf(address(this)) - balBefore != amount) revert TransferFailed();
        locks.push(Lock(token, msg.sender, amount, unlockTime, false));
        lockId = locks.length - 1;
        emit Locked(lockId, token, msg.sender, amount, unlockTime);
    }
    function extend(uint256 lockId, uint64 newUnlockTime) external {
        if (lockId >= locks.length) revert LockNotFound();
        Lock storage l = locks[lockId];
        if (l.owner != msg.sender) revert NotLockOwner();
        if (l.withdrawn) revert AlreadyWithdrawn();
        if (newUnlockTime <= l.unlockTime) revert CannotShorten();
        l.unlockTime = newUnlockTime; emit Extended(lockId, newUnlockTime);
    }
    function withdraw(uint256 lockId) external nonReentrant {
        if (lockId >= locks.length) revert LockNotFound();
        Lock storage l = locks[lockId];
        if (l.owner != msg.sender) revert NotLockOwner();
        if (l.withdrawn) revert AlreadyWithdrawn();
        if (block.timestamp < l.unlockTime) revert StillLocked(l.unlockTime);
        l.withdrawn = true;
        if (!ILockToken(l.token).transfer(msg.sender, l.amount)) revert TransferFailed();
        emit Withdrawn(lockId, l.amount);
    }
    function lockCount() external view returns (uint256) { return locks.length; }
    function isLocked(uint256 lockId) external view returns (bool) {
        if (lockId >= locks.length) revert LockNotFound();
        Lock storage l = locks[lockId];
        return !l.withdrawn && block.timestamp < l.unlockTime;
    }
}
