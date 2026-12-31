// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

interface IPresaleToken {
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
    function transfer(address to, uint256 amount) external returns (bool);
    function balanceOf(address account) external view returns (uint256);
}

/// @title Presale
/// @notice Fixed-price presale with soft/hard cap (in wei), per-wallet cap
///         (anti-whale), optional whitelist, claim-after-success and
///         refund-if-soft-cap-missed paths.
/// @dev UNAUDITED - testnet / educational use only. Selling tokens is
///      regulated in most jurisdictions; this contract is not legal advice
///      and must not take real investor funds without audit + counsel.
///      Owner must fund this contract with sale tokens before claims open.
contract Presale {
    address public owner;
    IPresaleToken public immutable token;
    uint256 public immutable priceWeiPerToken; // wei per whole token (1e18 units)
    uint256 public immutable softCapWei;
    uint256 public immutable hardCapWei;
    uint256 public immutable maxPerWalletWei; // 0 = no per-wallet cap
    uint64 public immutable startTime;
    uint64 public immutable endTime;
    bool public whitelistOnly;
    bool public finalized;
    bool public paused;
    uint256 public totalRaisedWei;
    mapping(address => uint256) public contributedWei;
    mapping(address => bool) public whitelisted;
    mapping(address => bool) public claimed;
    uint256 private _lock = 1;

    event Contributed(address indexed buyer, uint256 weiAmount, uint256 tokenAmount);
    event WhitelistUpdated(address indexed account, bool allowed);
    event Finalized(bool success, uint256 totalRaisedWei);
    event Claimed(address indexed buyer, uint256 tokenAmount);
    event Refunded(address indexed buyer, uint256 weiAmount);
    event Paused(bool paused);
    event ProceedsWithdrawn(address indexed to, uint256 amount);

    error NotOwner(); error ContractPaused(); error ZeroAddress(); error ZeroAmount();
    error InvalidParams(); error SaleNotActive(); error NotWhitelisted();
    error HardCapExceeded(); error WalletCapExceeded(); error AlreadyFinalized();
    error NotFinalized(); error SaleFailed(); error SaleSucceeded();
    error AlreadyClaimed(); error NothingToClaim(); error TransferFailed(); error Reentrant();

    modifier onlyOwner() { if (msg.sender != owner) revert NotOwner(); _; }
    modifier nonReentrant() {
        if (_lock != 1) revert Reentrant(); _lock = 2; _; _lock = 1;
    }

    constructor(address token_, uint256 priceWeiPerToken_, uint256 softCapWei_,
        uint256 hardCapWei_, uint256 maxPerWalletWei_, uint64 startTime_, uint64 endTime_,
        bool whitelistOnly_)
    {
        if (token_ == address(0)) revert ZeroAddress();
        if (priceWeiPerToken_ == 0 || hardCapWei_ == 0 || softCapWei_ == 0
            || softCapWei_ > hardCapWei_ || endTime_ <= startTime_) revert InvalidParams();
        owner = msg.sender; token = IPresaleToken(token_);
        priceWeiPerToken = priceWeiPerToken_; softCapWei = softCapWei_;
        hardCapWei = hardCapWei_; maxPerWalletWei = maxPerWalletWei_;
        startTime = startTime_; endTime = endTime_; whitelistOnly = whitelistOnly_;
    }

    function setPaused(bool paused_) external onlyOwner { paused = paused_; emit Paused(paused_); }
    function setWhitelisted(address account, bool allowed) external onlyOwner {
        if (account == address(0)) revert ZeroAddress();
        whitelisted[account] = allowed; emit WhitelistUpdated(account, allowed);
    }
    function setWhitelistedBatch(address[] calldata accounts, bool allowed) external onlyOwner {
        for (uint256 i = 0; i < accounts.length; i++) {
            if (accounts[i] == address(0)) revert ZeroAddress();
            whitelisted[accounts[i]] = allowed; emit WhitelistUpdated(accounts[i], allowed);
        }
    }

    function tokensForWei(uint256 weiAmount) public view returns (uint256) {
        return (weiAmount * 1e18) / priceWeiPerToken;
    }
    function softCapMet() public view returns (bool) { return totalRaisedWei >= softCapWei; }

    function contribute() external payable nonReentrant {
        if (paused) revert ContractPaused();
        if (finalized || block.timestamp < startTime || block.timestamp > endTime) revert SaleNotActive();
        if (msg.value == 0) revert ZeroAmount();
        if (whitelistOnly && !whitelisted[msg.sender]) revert NotWhitelisted();
        if (totalRaisedWei + msg.value > hardCapWei) revert HardCapExceeded();
        if (maxPerWalletWei != 0 && contributedWei[msg.sender] + msg.value > maxPerWalletWei) {
            revert WalletCapExceeded();
        }
        contributedWei[msg.sender] += msg.value;
        totalRaisedWei += msg.value;
        emit Contributed(msg.sender, msg.value, tokensForWei(msg.value));
    }

    /// @notice Permissionless after the sale ends (or hard cap fills): if
    ///         only the owner could finalize, a vanished owner would lock
    ///         every contributor's refund/claim forever.
    function finalize() external {
        if (finalized) revert AlreadyFinalized();
        if (block.timestamp <= endTime && totalRaisedWei < hardCapWei) revert SaleNotActive();
        finalized = true;
        emit Finalized(softCapMet(), totalRaisedWei);
    }

    function claim() external nonReentrant {
        if (!finalized) revert NotFinalized();
        if (!softCapMet()) revert SaleFailed();
        if (claimed[msg.sender]) revert AlreadyClaimed();
        uint256 amount = tokensForWei(contributedWei[msg.sender]);
        if (amount == 0) revert NothingToClaim();
        claimed[msg.sender] = true;
        if (!token.transfer(msg.sender, amount)) revert TransferFailed();
        emit Claimed(msg.sender, amount);
    }

    function refund() external nonReentrant {
        if (!finalized) revert NotFinalized();
        if (softCapMet()) revert SaleSucceeded();
        uint256 amount = contributedWei[msg.sender];
        if (amount == 0) revert NothingToClaim();
        contributedWei[msg.sender] = 0;
        (bool ok,) = msg.sender.call{value: amount}("");
        if (!ok) revert TransferFailed();
        emit Refunded(msg.sender, amount);
    }

    /// @notice Owner collects proceeds only after a successful finalize.
    function withdrawProceeds() external onlyOwner nonReentrant {
        if (!finalized) revert NotFinalized();
        if (!softCapMet()) revert SaleFailed();
        uint256 amount = address(this).balance;
        (bool ok,) = owner.call{value: amount}("");
        if (!ok) revert TransferFailed();
        emit ProceedsWithdrawn(owner, amount);
    }
}
