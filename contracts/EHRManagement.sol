// SPDX-License-Identifier: MIT

pragma solidity ^0.8.39;

contract EHRManagement {

    address public immutable admin;

    constructor() {
        admin = msg.sender;
    }

    modifier onlyAdmin() {
        require(msg.sender == admin, "Only admin");
        _;
    }

    struct EHRRecord {
        uint256 recordId;
        bytes32 contentHash;
        string encryptedCID;
        uint256 createdAt;
        address uploadedBy;
    }

    mapping(address => bool) public registeredPatients;
    mapping(address => bool) public registeredProviders;

    mapping(address => mapping(address => bool)) private providerAccess;

    mapping(address => EHRRecord[]) private patientRecords;

    mapping(address => uint256) public recordCount;

    event PatientRegistered(address indexed patient);
    event ProviderRegistered(address indexed provider);
    event AccessGranted(address indexed patient, address indexed provider);
    event AccessRevoked(address indexed patient, address indexed provider);

    event RecordAdded(
        address indexed patient,
        uint256 recordId,
        bytes32 contentHash,
        string encryptedCID,
        address uploadedBy
    );

    modifier onlyPatient() {
        require(registeredPatients[msg.sender], "Patient not registered");
        _;
    }

    function registerPatient() external {
        require(!registeredPatients[msg.sender], "Patient already registered");

        registeredPatients[msg.sender] = true;

        emit PatientRegistered(msg.sender);
    }

    function registerProvider(address provider) external onlyAdmin {
        require(provider != address(0), "Invalid provider address");
        require(!registeredProviders[provider], "Provider already registered");

        registeredProviders[provider] = true;

        emit ProviderRegistered(provider);
    }

    function grantAccess(address provider) external onlyPatient {
        require(registeredProviders[provider], "Provider not registered");
        require(!providerAccess[msg.sender][provider], "Access already granted");

        providerAccess[msg.sender][provider] = true;

        emit AccessGranted(msg.sender, provider);
    }

    function revokeAccess(address provider) external onlyPatient {
        require(providerAccess[msg.sender][provider], "Access not granted");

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
    ) external onlyPatient {
        require(contentHash != bytes32(0), "Invalid content hash");
        require(bytes(encryptedCID).length > 0, "Encrypted CID required");

        uint256 newRecordId = recordCount[msg.sender] + 1;

        patientRecords[msg.sender].push(
            EHRRecord({
                recordId: newRecordId,
                contentHash: contentHash,
                encryptedCID: encryptedCID,
                createdAt: block.timestamp,
                uploadedBy: msg.sender
            })
        );

        recordCount[msg.sender] = newRecordId;

        emit RecordAdded(
            msg.sender,
            newRecordId,
            contentHash,
            encryptedCID,
            msg.sender
        );
    }

    function addRecordsBatch(
        bytes32[] calldata contentHashes,
        string[] calldata encryptedCIDs
    ) external onlyPatient {
        require(contentHashes.length > 0, "Batch cannot be empty");
        require(
            contentHashes.length == encryptedCIDs.length,
            "Array length mismatch"
        );
        require(contentHashes.length <= 50, "Batch size exceeds limit");

        for (uint256 i = 0; i < contentHashes.length; i++) {
            require(contentHashes[i] != bytes32(0), "Invalid content hash");
            require(bytes(encryptedCIDs[i]).length > 0, "Encrypted CID required");

            uint256 newRecordId = recordCount[msg.sender] + 1;

            patientRecords[msg.sender].push(
                EHRRecord({
                    recordId: newRecordId,
                    contentHash: contentHashes[i],
                    encryptedCID: encryptedCIDs[i],
                    createdAt: block.timestamp,
                    uploadedBy: msg.sender
                })
            );

            recordCount[msg.sender] = newRecordId;

            emit RecordAdded(
                msg.sender,
                newRecordId,
                contentHashes[i],
                encryptedCIDs[i],
                msg.sender
            );
        }
    }

    function getRecord(
        address patient,
        uint256 recordId
    ) external view returns (EHRRecord memory) {
        require(registeredPatients[patient], "Patient not registered");

        require(
            msg.sender == patient || providerAccess[patient][msg.sender],
            "Access denied"
        );

        require(
            recordId > 0 && recordId <= recordCount[patient],
            "Record does not exist"
        );

        return patientRecords[patient][recordId - 1];
    }
}

