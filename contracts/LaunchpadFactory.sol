// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import "./LaunchToken.sol";

/// @title LaunchpadFactory
/// @notice Deploys fixed-supply LaunchTokens for a flat creation fee and
///         keeps a public registry of everything launched through it.
/// @dev UNAUDITED - testnet / educational use only. Launching a token has
///      legal consequences (securities, tax, consumer protection) that this
///      contract does not address.
contract LaunchpadFactory {
    address public owner;
    uint256 public creationFeeWei;
    bool public paused;
    address public pendingOwner;
    uint256 public constant MAX_CREATION_FEE_WEI = 1 ether;

    address[] public launchedTokens;
    mapping(address => address[]) public tokensByCreator;
    mapping(address => bool) public isLaunchedToken;

    event TokenLaunched(
        address indexed token, address indexed creator, string name, string symbol, uint256 supply
    );
    event CreationFeeUpdated(uint256 feeWei);
    event FeesWithdrawn(address indexed to, uint256 amount);
    event Paused(bool paused);
    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);

    error NotOwner();
    error ContractPaused();
    error InsufficientFee();
    error ZeroSupply();
    error WithdrawFailed();
    error FeeTooHigh();
    error ZeroAddress();
    error EmptyName();

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    constructor(uint256 creationFeeWei_) {
        if (creationFeeWei_ > MAX_CREATION_FEE_WEI) revert FeeTooHigh();
        owner = msg.sender;
        creationFeeWei = creationFeeWei_;
    }

    /// @notice Launch a new token. Full supply goes to the caller, who then
    ///         funds vesting schedules / liquidity from their own wallet.
    /// @dev Overpaid fees are refunded.
    function launchToken(string calldata name_, string calldata symbol_, uint256 supply)
        external
        payable
        returns (address token)
    {
        if (paused) revert ContractPaused();
        if (supply == 0) revert ZeroSupply();
        if (bytes(name_).length == 0 || bytes(symbol_).length == 0) revert EmptyName();
        if (msg.value < creationFeeWei) revert InsufficientFee();

        LaunchToken deployed = new LaunchToken(name_, symbol_, supply, msg.sender);
        token = address(deployed);
        launchedTokens.push(token);
        tokensByCreator[msg.sender].push(token);
        isLaunchedToken[token] = true;
        emit TokenLaunched(token, msg.sender, name_, symbol_, supply);

        uint256 refund = msg.value - creationFeeWei;
        if (refund > 0) {
            (bool ok,) = msg.sender.call{value: refund}("");
            if (!ok) revert WithdrawFailed();
        }
    }

    function launchedTokenCount() external view returns (uint256) {
        return launchedTokens.length;
    }

    function setCreationFee(uint256 feeWei) external onlyOwner {
        if (feeWei > MAX_CREATION_FEE_WEI) revert FeeTooHigh();
        creationFeeWei = feeWei;
        emit CreationFeeUpdated(feeWei);
    }

    function setPaused(bool paused_) external onlyOwner {
        paused = paused_; emit Paused(paused_);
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
    function launchedTokensPage(uint256 offset, uint256 limit)
        external view returns (address[] memory page)
    {
        uint256 total = launchedTokens.length;
        if (offset >= total || limit == 0) return new address[](0);
        uint256 end = limit > total - offset ? total : offset + limit;
        page = new address[](end - offset);
        for (uint256 i = offset; i < end; i++) page[i - offset] = launchedTokens[i];
    }
    function tokensByCreatorCount(address creator) external view returns (uint256) {
        return tokensByCreator[creator].length;
    }

    function withdrawFees() external onlyOwner {
        uint256 amount = address(this).balance;
        (bool ok,) = owner.call{value: amount}("");
        if (!ok) revert WithdrawFailed();
        emit FeesWithdrawn(owner, amount);
    }
}
