// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title LaunchToken
/// @notice ERC-20 style launch token with built-in linear vesting schedules
///         (cliff + duration) for team / investor / advisor allocations.
/// @dev UNAUDITED - testnet / educational use only. Pause, burn and an
///      optional anti-whale max-wallet cap (owner-configured, exempt list
///      for LP/vesting) are included; max-wallet can be abused by owners,
///      so holders should verify it is disabled or reasonably set. Fixed supply minted at
///      deployment; no mint function exists afterwards. Vesting tokens must
///      first be transferred into this contract by the owner, then allocated
///      with createVestingSchedule. Beneficiaries call release() themselves.
contract LaunchToken {
    string public name;
    string public symbol;
    uint8 public constant decimals = 18;
    uint256 public totalSupply;

    address public owner;
    address public pendingOwner;
    bool public paused;
    uint256 public maxWalletBps; // 0 = disabled; anti-whale cap in bps of supply
    mapping(address => bool) public maxWalletExempt;
    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;

    struct VestingSchedule {
        address beneficiary;
        uint256 totalAmount;
        uint256 released;
        uint64 start; // unix timestamp vesting begins
        uint64 cliff; // seconds after start before anything unlocks
        uint64 duration; // seconds after start until fully vested
        bool revocable;
        bool revoked;
    }

    VestingSchedule[] public vestingSchedules;
    /// @notice Tokens reserved for vesting schedules not yet released/revoked.
    uint256 public totalVestingReserved;

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner_, address indexed spender, uint256 value);
    event VestingScheduleCreated(
        uint256 indexed scheduleId, address indexed beneficiary, uint256 amount
    );
    event VestingReleased(uint256 indexed scheduleId, address indexed beneficiary, uint256 amount);
    event VestingRevoked(uint256 indexed scheduleId, uint256 returnedToOwner);
    event Paused(bool paused);
    event MaxWalletUpdated(uint256 maxWalletBps);
    event Burned(address indexed from, uint256 amount);
    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);

    error NotOwner();
    error ZeroAddress();
    error ZeroAmount();
    error InsufficientBalance();
    error InsufficientAllowance();
    error InsufficientVestingReserve();
    error InvalidVestingParams();
    error NothingToRelease();
    error NotRevocable();
    error AlreadyRevoked();
    error ContractPaused();
    error MaxWalletExceeded();

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }
    modifier whenNotPaused() {
        if (paused) revert ContractPaused();
        _;
    }

    function setPaused(bool paused_) external onlyOwner { paused = paused_; emit Paused(paused_); }
    event MaxWalletExemptUpdated(address indexed account, bool exempt);
    function setMaxWalletBps(uint256 bps) external onlyOwner {
        if (bps > 10_000) revert MaxWalletExceeded();
        maxWalletBps = bps; emit MaxWalletUpdated(bps);
    }
    function setMaxWalletExempt(address account, bool exempt) external onlyOwner {
        if (account == address(0)) revert ZeroAddress();
        maxWalletExempt[account] = exempt;
        emit MaxWalletExemptUpdated(account, exempt);
    }
    function transferOwnership(address newOwner) external onlyOwner {
        if (newOwner == address(0)) revert ZeroAddress();
        pendingOwner = newOwner;
    }
    function acceptOwnership() external {
        if (msg.sender != pendingOwner) revert NotOwner();
        emit OwnershipTransferred(owner, pendingOwner);
        owner = pendingOwner; pendingOwner = address(0);
    }
    /// @notice Burn your own tokens (deflationary mechanic, opt-in per holder).
    function burn(uint256 amount) external whenNotPaused {
        if (amount == 0) revert ZeroAmount();
        if (balanceOf[msg.sender] < amount) revert InsufficientBalance();
        balanceOf[msg.sender] -= amount; totalSupply -= amount;
        emit Transfer(msg.sender, address(0), amount); emit Burned(msg.sender, amount);
    }

    /// @param recipient Receives the full fixed supply (the launch creator).
    constructor(string memory name_, string memory symbol_, uint256 supply, address recipient) {
        if (recipient == address(0)) revert ZeroAddress();
        if (supply == 0) revert ZeroAmount();
        name = name_;
        symbol = symbol_;
        owner = recipient;
        totalSupply = supply;
        balanceOf[recipient] = supply;
        emit Transfer(address(0), recipient, supply);
    }

    // ------------------------------------------------------------------
    // ERC-20 interface
    // ------------------------------------------------------------------

    function approve(address spender, uint256 amount) external returns (bool) {
        if (spender == address(0)) revert ZeroAddress();
        allowance[msg.sender][spender] = amount;
        emit Approval(msg.sender, spender, amount);
        return true;
    }

    function transfer(address to, uint256 amount) external returns (bool) {
        _transfer(msg.sender, to, amount);
        return true;
    }

    function transferFrom(address from, address to, uint256 amount) external returns (bool) {
        uint256 allowed = allowance[from][msg.sender];
        if (allowed < amount) revert InsufficientAllowance();
        if (allowed != type(uint256).max) {
            allowance[from][msg.sender] = allowed - amount;
        }
        _transfer(from, to, amount);
        return true;
    }

    function _transfer(address from, address to, uint256 amount) internal {
        if (paused) revert ContractPaused();
        if (to == address(0)) revert ZeroAddress();
        if (balanceOf[from] < amount) revert InsufficientBalance();
        if (maxWalletBps != 0 && !maxWalletExempt[to] && to != address(this)
            && balanceOf[to] + amount > (totalSupply * maxWalletBps) / 10_000) {
            revert MaxWalletExceeded();
        }
        _move(from, to, amount);
    }
    /// @dev Raw balance move for vesting release/revoke: vested tokens must
    ///      remain claimable even while paused or above the max-wallet cap,
    ///      otherwise an owner could lock beneficiaries out indefinitely.
    function _move(address from, address to, uint256 amount) internal {
        balanceOf[from] -= amount;
        balanceOf[to] += amount;
        emit Transfer(from, to, amount);
    }

    // ------------------------------------------------------------------
    // Vesting
    // ------------------------------------------------------------------

    /// @notice Allocate a vesting schedule from tokens already held by this
    ///         contract. Owner must `transfer` tokens here first.
    /// @param start Unix timestamp vesting starts (may be in the future).
    /// @param cliff Seconds after `start` before the first unlock.
    /// @param duration Seconds after `start` until 100% vested (>= cliff).
    function createVestingSchedule(
        address beneficiary,
        uint256 amount,
        uint64 start,
        uint64 cliff,
        uint64 duration,
        bool revocable
    ) external onlyOwner returns (uint256 scheduleId) {
        if (beneficiary == address(0)) revert ZeroAddress();
        if (amount == 0) revert ZeroAmount();
        if (duration == 0 || cliff > duration) revert InvalidVestingParams();
        uint256 available = balanceOf[address(this)] - totalVestingReserved;
        if (available < amount) revert InsufficientVestingReserve();

        totalVestingReserved += amount;
        vestingSchedules.push(
            VestingSchedule({
                beneficiary: beneficiary,
                totalAmount: amount,
                released: 0,
                start: start,
                cliff: cliff,
                duration: duration,
                revocable: revocable,
                revoked: false
            })
        );
        scheduleId = vestingSchedules.length - 1;
        emit VestingScheduleCreated(scheduleId, beneficiary, amount);
    }

    /// @notice Amount vested (unlocked) so far for a schedule, released or not.
    error ScheduleNotFound();
    function vestedAmount(uint256 scheduleId) public view returns (uint256) {
        if (scheduleId >= vestingSchedules.length) revert ScheduleNotFound();
        VestingSchedule storage s = vestingSchedules[scheduleId];
        if (block.timestamp < uint256(s.start) + s.cliff) return 0;
        if (block.timestamp >= uint256(s.start) + s.duration) return s.totalAmount;
        uint256 elapsed = block.timestamp - s.start;
        return (s.totalAmount * elapsed) / s.duration;
    }

    function releasableAmount(uint256 scheduleId) public view returns (uint256) {
        VestingSchedule storage s = vestingSchedules[scheduleId];
        if (s.revoked) return 0;
        return vestedAmount(scheduleId) - s.released;
    }

    /// @notice Beneficiary (or anyone, funds go to beneficiary) claims unlocked tokens.
    function release(uint256 scheduleId) external {
        VestingSchedule storage s = vestingSchedules[scheduleId];
        uint256 amount = releasableAmount(scheduleId);
        if (amount == 0) revert NothingToRelease();
        s.released += amount;
        totalVestingReserved -= amount;
        _move(address(this), s.beneficiary, amount);
        emit VestingReleased(scheduleId, s.beneficiary, amount);
    }

    /// @notice Revoke a revocable schedule: vested-but-unreleased tokens go to
    ///         the beneficiary, the unvested remainder returns to the owner.
    function revoke(uint256 scheduleId) external onlyOwner {
        VestingSchedule storage s = vestingSchedules[scheduleId];
        if (!s.revocable) revert NotRevocable();
        if (s.revoked) revert AlreadyRevoked();
        uint256 vested = vestedAmount(scheduleId);
        uint256 dueToBeneficiary = vested - s.released;
        uint256 returned = s.totalAmount - vested;
        s.revoked = true;
        s.released = vested;
        totalVestingReserved -= (dueToBeneficiary + returned);
        if (dueToBeneficiary > 0) _move(address(this), s.beneficiary, dueToBeneficiary);
        if (returned > 0) _move(address(this), owner, returned);
        emit VestingRevoked(scheduleId, returned);
    }

    function vestingScheduleCount() external view returns (uint256) {
        return vestingSchedules.length;
    }
}
