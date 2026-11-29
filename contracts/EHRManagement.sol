
// SPDX-License-Identifier: MIT
pragma solidity ^0.8.39;

contract EHRManagement {

    struct EHRRecord {
        uint256 recordId;
        bytes32 contentHash;
        string encryptedCID;
        uint256 createdAt;
        address uploadedBy;
    }

    mapping(address => bool) public registeredPatients;
    mapping(address => bool) public registeredProviders;

    mapping(address => mapping(address => bool))
        private providerAccess;

    mapping(address => mapping(uint256 => EHRRecord))
        private patientRecords;

    mapping(address => uint256) public recordCount;

    event PatientRegistered(address indexed patient);
    event ProviderRegistered(address indexed provider);

    event AccessGranted(
        address indexed patient,
        address indexed provider
    );

    event AccessRevoked(
        address indexed patient,
        address indexed provider
    );

    event RecordAdded(
        address indexed patient,
        uint256 indexed recordId,
        bytes32 contentHash,
        string encryptedCID,
        uint256 timestamp
    );

    modifier onlyPatient() {
        require(
            registeredPatients[msg.sender],
            "Patient not registered"
        );
        _;
    }

    function registerPatient() external {
        require(
            !registeredPatients[msg.sender],
            "Patient already registered"
        );

        registeredPatients[msg.sender] = true;
        emit PatientRegistered(msg.sender);
    }

    function registerProvider() external {
        require(
            !registeredProviders[msg.sender],
            "Provider already registered"
        );

        registeredProviders[msg.sender] = true;
        emit ProviderRegistered(msg.sender);
    }

    function grantAccess(address provider) external onlyPatient {
        require(
            registeredProviders[provider],
            "Provider not registered"
        );

        require(
            !providerAccess[msg.sender][provider],
            "Access already granted"
        );

        providerAccess[msg.sender][provider] = true;

        emit AccessGranted(msg.sender, provider);
    }

    function revokeAccess(address provider) external onlyPatient {
        require(
            providerAccess[msg.sender][provider],
            "Access not granted"
        );

        providerAccess[msg.sender][provider] = false;

        emit AccessRevoked(msg.sender, provider);
    }

    function hasAccess(
        address patient,
        address provider
    ) external view returns (bool) {
        return providerAccess[patient][provider];
    }

    function addRecord(
        bytes32 contentHash,
        string calldata encryptedCID
    ) external onlyPatient returns (uint256) {

        require(
            contentHash != bytes32(0),
            "Invalid content hash"
        );

        require(
            bytes(encryptedCID).length > 0,
            "Encrypted CID required"
        );

        recordCount[msg.sender]++;

        uint256 newRecordId = recordCount[msg.sender];

        patientRecords[msg.sender][newRecordId] = EHRRecord({
            recordId: newRecordId,
            contentHash: contentHash,
            encryptedCID: encryptedCID,
            createdAt: block.timestamp,
            uploadedBy: msg.sender
        });

        emit RecordAdded(
            msg.sender,
            newRecordId,
            contentHash,
            encryptedCID,
            block.timestamp
        );

        return newRecordId;
    }

    function getRecord(
        address patient,
        uint256 recordId
    )
        external
        view
        returns (
            uint256,
            bytes32,
            string memory,
            uint256,
            address
        )
    {
        require(
            registeredPatients[patient],
            "Patient not registered"
        );

        require(
            msg.sender == patient ||
            providerAccess[patient][msg.sender],
            "Access denied"
        );

        require(
            recordId > 0 && recordId <= recordCount[patient],
            "Record does not exist"
        );

        EHRRecord storage record =
            patientRecords[patient][recordId];

        return (
            record.recordId,
            record.contentHash,
            record.encryptedCID,
            record.createdAt,
            record.uploadedBy
        );
    }
}

