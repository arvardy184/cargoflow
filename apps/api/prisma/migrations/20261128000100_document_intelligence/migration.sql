-- AlterTable
ALTER TABLE `AuditLog` MODIFY `entityType` ENUM('SHIPMENT', 'CUSTOMER', 'CONTAINER', 'DOCUMENT') NOT NULL;

-- CreateTable
CREATE TABLE `Document` (
    `id` VARCHAR(30) NOT NULL,
    `filename` VARCHAR(120) NOT NULL,
    `mime` VARCHAR(30) NOT NULL,
    `digest` CHAR(64) NOT NULL,
    `approvedNumber` VARCHAR(200) NULL,
    `status` ENUM('UPLOADED', 'PROCESSING', 'REVIEW_REQUIRED', 'APPROVED', 'REJECTED', 'FAILED') NOT NULL DEFAULT 'UPLOADED',
    `version` INTEGER NOT NULL DEFAULT 1,
    `extraction` JSON NULL,
    `reviewed` JSON NULL,
    `failure` VARCHAR(200) NULL,
    `uploaderId` VARCHAR(30) NOT NULL,
    `shipmentId` VARCHAR(30) NULL,
    `createdAt` DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    `updatedAt` DATETIME(3) NOT NULL,

    UNIQUE INDEX `Document_digest_key`(`digest`),
    UNIQUE INDEX `Document_approvedNumber_key`(`approvedNumber`),
    UNIQUE INDEX `Document_shipmentId_key`(`shipmentId`),
    INDEX `Document_uploaderId_createdAt_idx`(`uploaderId`, `createdAt`),
    PRIMARY KEY (`id`)
) DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- CreateTable
CREATE TABLE `DocumentFile` (
    `documentId` VARCHAR(30) NOT NULL,
    `original` MEDIUMBLOB NOT NULL,
    `preview` MEDIUMBLOB NULL,

    PRIMARY KEY (`documentId`)
) DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- AddForeignKey
ALTER TABLE `Document` ADD CONSTRAINT `Document_uploaderId_fkey` FOREIGN KEY (`uploaderId`) REFERENCES `User`(`id`) ON DELETE RESTRICT ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE `Document` ADD CONSTRAINT `Document_shipmentId_fkey` FOREIGN KEY (`shipmentId`) REFERENCES `Shipment`(`id`) ON DELETE RESTRICT ON UPDATE CASCADE;

-- AddForeignKey
ALTER TABLE `DocumentFile` ADD CONSTRAINT `DocumentFile_documentId_fkey` FOREIGN KEY (`documentId`) REFERENCES `Document`(`id`) ON DELETE CASCADE ON UPDATE CASCADE;
